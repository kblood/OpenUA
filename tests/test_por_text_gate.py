"""Tests for tools/por_text_gate.py (Pool of Radiance M3 on-screen text gate, observation only).

All inputs are synthetic. A fake install (``data/install`` under tmp_path) holds hand-made
``ECL<n>.DAX`` archives whose PRINT (0x11) operands carry 0x80 payloads encoded by a local
inverse 6-bit encoder. A fake event-probe run folder (``events.json`` in the real schema
plus 1 MiB before/after RAM dumps) is built per test. Nothing under the repository and no
retail file is read or written.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

TOOLS = str(Path(__file__).resolve().parents[1] / "tools")
sys.path.insert(0, TOOLS)
import por_text_gate as g  # noqa: E402

DUMP = 1048576
ZERO = bytes(DUMP)
EVENT_SCHEMA = "openua.por-event-probe"


# --------------------------------------------------------------------------
# Local inverse 6-bit encoder and ECL DAX builder (copied, not imported from tests)
# --------------------------------------------------------------------------

def value_of(ch: str) -> int:
    c = ord(ch)
    if 0x41 <= c <= 0x5F:
        return c - 0x40
    if 0x20 <= c <= 0x3F:
        return c
    raise ValueError("not representable: %r" % ch)


def pack(values: list[int]) -> bytes:
    vals = list(values)
    while len(vals) % 4:
        vals.append(0)
    bits = "".join(format(v, "06b") for v in vals)
    return int(bits, 2).to_bytes(len(bits) // 8, "big")


def enc(text: str) -> bytes:
    return pack([value_of(c) for c in text])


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


def make_block(payloads: list[bytes]) -> bytes:
    header = b"\x88\x13" + (b"\x01\x01\x00\x00" * 5)
    body = b"".join(bytes([0x11, 0x80, len(p)]) + p for p in payloads)
    return header + body


def make_install(root: Path, archives: dict[str, list[tuple[int, list[str]]]]) -> Path:
    """archives: {"ECL2.DAX": [(block_id, [text, ...]), ...]} -> install folder."""
    install = root / "install"
    install.mkdir(parents=True)
    for name, blocks in archives.items():
        built = [(bid, make_block([enc(t) for t in texts])) for bid, texts in blocks]
        (install / name).write_bytes(make_dax(built))
    return install


def base_install(root: Path, texts: list[str], block_id: int = 20) -> Path:
    return make_install(root, {"ECL2.DAX": [(block_id, texts)]})


# --------------------------------------------------------------------------
# Fake event-probe run folder
# --------------------------------------------------------------------------

def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _dump_entry(rel: str, data: bytes) -> dict:
    return {"file": rel, "bytes": len(data), "sha256": _sha(data)}


def make_run(root: Path, name: str, cells: list[dict]) -> Path:
    """cells: dicts with index, block, x, y, facing, status, reason, texts, and dumps
    ('both' default, 'none', 'before', 'after'). ``texts`` are planted into the after dump."""
    run = root / name
    (run / "ram").mkdir(parents=True)
    records = []
    for c in cells:
        n = c["index"]
        dumps = c.get("dumps", "both")
        # before_texts are planted at a DIFFERENT offset than texts, so the same string is a
        # changed run in AFTER that also occurs in BEFORE (on screen before entry).
        barr = bytearray(ZERO)
        for j, t in enumerate(c.get("before_texts", [])):
            off = 0x8000 + n * 0x400 + j * 0x80
            barr[off:off + len(t)] = t.encode("ascii")
        before_b = bytes(barr)
        arr = bytearray(ZERO)
        for j, t in enumerate(c.get("texts", [])):
            # ``text_at`` (optional) pins each text to an explicit AFTER offset (cross-cell tests).
            off = c["text_at"][j] if "text_at" in c else 0x4000 + n * 0x400 + j * 0x80
            arr[off:off + len(t)] = t.encode("ascii")
        after_b = bytes(arr)
        baseline = after = None
        if dumps in ("both", "before"):
            rel = "ram/cell%03d-before.bin" % n
            (run / rel).write_bytes(before_b)
            baseline = {"pos": {"x": c["x"], "y": c["y"], "facing": c["facing"]},
                        "ram": _dump_entry(rel, before_b)}
        if dumps in ("both", "after"):
            rel = "ram/cell%03d-after.bin" % n
            (run / rel).write_bytes(after_b)
            after = {"pos": {"x": c["x"], "y": c["y"], "facing": c["facing"]},
                     "moved": True, "reached": True, "abnormal": False,
                     "ram": _dump_entry(rel, after_b)}
        records.append({
            "index": n, "block": c["block"], "x": c["x"], "y": c["y"], "facing": c["facing"],
            "note": None, "status": c.get("status", "ok"), "reason": c.get("reason"),
            "detail": None, "approach": None, "geo_poked": False, "approach_attempts": 1,
            "approach_observed_hex": None, "baseline": baseline, "after": after,
            "after_keys": None, "recovery": None,
        })
    doc = {"schema": EVENT_SCHEMA, "schema_version": 1, "tool": "por_event_probe/1",
           "playable": False, "observation_only": True, "status": "finished",
           "records": records, "events": [], "counts": {"cells": len(cells)}}
    (run / "events.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return run


def snapshot(folder: Path) -> dict:
    return {str(p.relative_to(folder)).replace("\\", "/"): _sha(p.read_bytes())
            for p in sorted(folder.rglob("*")) if p.is_file()}


def gate(install: Path, runs: list[Path], out: Path, *extra: str) -> int:
    argv = ["--install", str(install)]
    for r in runs:
        argv += ["--run", str(r)]
    argv += ["--out", str(out)] + list(extra)
    return g.main(argv)


def load(out: Path) -> dict:
    return json.loads((out / "text-gate.json").read_text(encoding="utf-8"))


def md_verdict_line(out: Path) -> str:
    lines = (out / "text-gate.md").read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("# ")
    return next(ln for ln in lines[1:] if ln.strip())


# Distinct 20+ uppercase texts, each well above the 8-character minimum overlap.
TEXTS = ["MESSAGE NUMBER %02d OF TWENTY" % i for i in range(1, 25)]


def sandbox(tmp_path: Path) -> Path:
    """A 'data' folder holds the install, the runs, and the outputs (so the out check passes)."""
    root = tmp_path / "data"
    root.mkdir()
    return root


def out_of(root: Path, name: str = "gate") -> Path:
    return root / name


# --------------------------------------------------------------------------
# Counting and verdicts
# --------------------------------------------------------------------------

def test_three_distinct_strings_in_two_cells_not_met(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0], TEXTS[1], TEXTS[2]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0,
         "texts": [TEXTS[0], TEXTS[1]]},
        {"index": 2, "block": "GEO2.DAX/20", "x": 2, "y": 0, "facing": 0,
         "texts": [TEXTS[2]]},
    ])
    out = out_of(root)
    assert gate(install, [run], out) == 0
    doc = load(out)
    assert doc["gate"]["result"] == "gate-not-met"
    assert doc["gate"]["distinct_exact_strings"] == 3
    assert doc["gate"]["distinct_cells"] == 2
    assert "have 3 of 20" in md_verdict_line(out)


def test_verdict_is_first_line_after_title(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": [TEXTS[0]]}])
    out = out_of(root)
    gate(install, [run], out)
    assert md_verdict_line(out).startswith("**Verdict: `gate-not-met`**")


def test_same_string_in_two_cells_counts_once(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": [TEXTS[0]]},
        {"index": 2, "block": "GEO2.DAX/20", "x": 2, "y": 0, "facing": 0, "texts": [TEXTS[0]]},
    ])
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    assert doc["gate"]["distinct_exact_strings"] == 1
    assert len(doc["strings"]) == 1
    assert doc["strings"][0]["cells"] == ["run1#1", "run1#2"]
    assert doc["strings"][0]["cell_count"] == 2
    assert doc["gate"]["distinct_cells"] == 2


def test_case_insensitive_only_never_counts(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0], TEXTS[1]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0,
         "texts": [TEXTS[0].lower()]},
        {"index": 2, "block": "GEO2.DAX/20", "x": 2, "y": 0, "facing": 0,
         "texts": [TEXTS[1].lower()]},
    ])
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    assert doc["gate"]["distinct_exact_strings"] == 0
    assert doc["gate"]["distinct_cells"] == 0
    assert doc["gate"]["result"] == "gate-not-met"
    assert len(doc["case_insensitive_only"]) == 2
    assert doc["counts"]["case_insensitive_only_strings"] == 2
    assert doc["strings"] == []


def test_case_insensitive_listed_separately_from_exact(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0], TEXTS[1]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0,
         "texts": [TEXTS[0], TEXTS[1].lower()]},
    ])
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    assert [s["text"] for s in doc["strings"]] == [TEXTS[0]]
    assert [s["text"] for s in doc["case_insensitive_only"]] == [TEXTS[1]]


def test_twenty_strings_in_five_cells_met(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, TEXTS[:20])
    cells = []
    for k in range(5):
        cells.append({"index": k + 1, "block": "GEO2.DAX/20", "x": k + 1, "y": 0, "facing": 0,
                      "texts": TEXTS[4 * k:4 * k + 4]})
    run = make_run(root / "runs", "run1", cells)
    out = out_of(root)
    assert gate(install, [run], out) == 0
    doc = load(out)
    assert doc["gate"]["result"] == "gate-met"
    assert doc["gate"]["distinct_exact_strings"] == 20
    assert doc["gate"]["distinct_cells"] == 5
    assert md_verdict_line(out).startswith("**Verdict: `gate-met`**")
    assert "have 20 of 20" in md_verdict_line(out)


def test_twenty_strings_in_three_cells_not_met_and_says_why(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, TEXTS[:20])
    spans = [(0, 7), (7, 14), (14, 20)]
    cells = [{"index": k + 1, "block": "GEO2.DAX/20", "x": k + 1, "y": 0, "facing": 0,
              "texts": TEXTS[a:b]} for k, (a, b) in enumerate(spans)]
    run = make_run(root / "runs", "run1", cells)
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    assert doc["gate"]["result"] == "gate-not-met"
    assert doc["gate"]["distinct_exact_strings"] == 20
    assert doc["gate"]["distinct_cells"] == 3
    line = md_verdict_line(out)
    assert "have 20 of 20" in line
    assert "3 of 5 required distinct cells" in line
    assert "cell count is not" in line


def test_twenty_strings_threshold_is_exact_not_rounded(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, TEXTS[:19])
    cells = [{"index": k + 1, "block": "GEO2.DAX/20", "x": k + 1, "y": 0, "facing": 0,
              "texts": TEXTS[a:b]} for k, (a, b) in enumerate([(0, 4), (4, 8), (8, 12),
                                                                (12, 16), (16, 19)])]
    run = make_run(root / "runs", "run1", cells)
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    assert doc["gate"]["distinct_exact_strings"] == 19
    assert doc["gate"]["result"] == "gate-not-met"
    assert "have 19 of 20" in md_verdict_line(out)


def test_same_coordinates_in_two_runs_count_as_one_cell(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0], TEXTS[1]])
    run_a = make_run(root / "runs", "runa", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 5, "y": 5, "facing": 0, "texts": [TEXTS[0]]}])
    run_b = make_run(root / "runs", "runb", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 5, "y": 5, "facing": 0, "texts": [TEXTS[1]]}])
    out = out_of(root)
    gate(install, [run_a, run_b], out)
    doc = load(out)
    assert doc["gate"]["distinct_exact_strings"] == 2
    assert doc["gate"]["distinct_cells"] == 1


def test_min_overlap_blocks_short_exact_matches(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": [TEXTS[0]]}])
    out = out_of(root)
    gate(install, [run], out, "--min-overlap", "60")
    doc = load(out)
    assert doc["gate"]["min_overlap"] == 60
    assert doc["gate"]["distinct_exact_strings"] == 0


def test_default_min_overlap_is_eight(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": [TEXTS[0]]}])
    out = out_of(root)
    gate(install, [run], out)
    assert load(out)["gate"]["min_overlap"] == 8


def test_failed_cell_is_compared_but_excluded_from_gate(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": [TEXTS[0]],
         "status": "failed", "reason": "approach-readback"}])
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    assert doc["gate"]["distinct_exact_strings"] == 0
    assert doc["cells"][0]["compared"] is True
    assert doc["cells"][0]["exact_hits"] == 1
    assert doc["cells"][0]["gate_eligible"] is False
    assert doc["excluded"] == [{"cell": "run1#1", "reason": "cell status failed"}]
    assert doc["cells"][0]["status"] == "failed"
    assert doc["cells"][0]["reason"] == "approach-readback"


def test_per_cell_report_fields(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": [TEXTS[0]]}])
    out = out_of(root)
    gate(install, [run], out)
    cell = load(out)["cells"][0]
    assert cell["dumps"] == {"before": True, "after": True}
    assert cell["ecl_block"] == "ECL2.DAX/20"
    assert cell["exact_strings"] == [TEXTS[0]]
    assert cell["exact_hits"] == 1
    assert cell["skipped"] is None


# --------------------------------------------------------------------------
# Skips
# --------------------------------------------------------------------------

def test_cells_with_missing_dumps_are_skipped_and_listed(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "dumps": "none"},
        {"index": 2, "block": "GEO2.DAX/20", "x": 2, "y": 0, "facing": 0, "dumps": "before",
         "texts": [TEXTS[0]]},
        {"index": 3, "block": "GEO2.DAX/20", "x": 3, "y": 0, "facing": 0, "dumps": "after",
         "texts": [TEXTS[0]]},
    ])
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    reasons = {s["cell"]: s["reason"] for s in doc["skipped"]}
    assert reasons == {"run1#1": "missing-dump-before-and-after",
                       "run1#2": "missing-dump-after",
                       "run1#3": "missing-dump-before"}
    assert doc["counts"]["cells_skipped"] == 3
    assert doc["counts"]["cells_with_both_dumps"] == 0
    assert "run1#2" in (out / "text-gate.md").read_text(encoding="utf-8")


def test_dump_sha_mismatch_is_skipped(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": [TEXTS[0]]}])
    (run / "ram" / "cell001-after.bin").write_bytes(bytes(DUMP))
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    assert doc["skipped"] == [{"cell": "run1#1", "reason": "dump-after-sha-mismatch"}]
    assert doc["gate"]["distinct_exact_strings"] == 0


def test_no_ecl_mapping_for_unparseable_block(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "BOGUS", "x": 1, "y": 0, "facing": 0, "texts": [TEXTS[0]]}])
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    assert doc["cells"][0]["ecl_mapping"] == "none"
    assert doc["skipped"][0]["reason"].startswith("no-ecl-mapping")


def test_ecl_block_missing_from_archive_is_skipped(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/99", "x": 1, "y": 0, "facing": 0, "texts": [TEXTS[0]]},
        {"index": 2, "block": "GEO7.DAX/20", "x": 2, "y": 0, "facing": 0, "texts": [TEXTS[0]]}])
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    reasons = {s["cell"]: s["reason"] for s in doc["skipped"]}
    assert reasons["run1#1"].startswith("ecl-block-unavailable")
    assert reasons["run1#2"].startswith("ecl-block-unavailable")
    assert doc["gate"]["distinct_exact_strings"] == 0


# --------------------------------------------------------------------------
# ECL block map
# --------------------------------------------------------------------------

def test_default_mapping_is_reported(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": [TEXTS[0]]}])
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    assert doc["ecl_block_mapping"] == [
        {"geo_block": "GEO2.DAX/20", "ecl_block": "ECL2.DAX/20", "source": "default"}]
    assert doc["inputs"]["ecl_block_map"] == {"file": None, "overrides": {}}
    assert "GEO2.DAX/20" in (out / "text-gate.md").read_text(encoding="utf-8")


def test_ecl_map_override_redirects_block(tmp_path):
    root = sandbox(tmp_path)
    other = "ZZZ QUITE A DIFFERENT TEXT"
    install = make_install(root, {
        "ECL2.DAX": [(20, [TEXTS[0]])],
        "ECL3.DAX": [(21, [other])],
    })
    mapfile = root / "map.json"
    mapfile.write_text(json.dumps({"GEO2.DAX/20": "ECL3.DAX/21"}), encoding="utf-8")
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": [other]},
        {"index": 2, "block": "GEO2.DAX/20", "x": 2, "y": 0, "facing": 0, "texts": [TEXTS[0]]},
    ])
    out = out_of(root)
    gate(install, [run], out, "--ecl-block-map", str(mapfile))
    doc = load(out)
    assert doc["ecl_block_mapping"] == [
        {"geo_block": "GEO2.DAX/20", "ecl_block": "ECL3.DAX/21", "source": "override"}]
    assert doc["inputs"]["ecl_block_map"]["file"] == "map.json"
    assert [s["text"] for s in doc["strings"]] == [other]
    assert doc["skipped"] == []


def test_ecl_map_override_keys_are_normalised(tmp_path):
    root = sandbox(tmp_path)
    install = make_install(root, {"ECL3.DAX": [(21, [TEXTS[0]])],
                                  "ECL2.DAX": [(20, [TEXTS[1]])]})
    mapfile = root / "map.json"
    mapfile.write_text(json.dumps({"geo2.dax/020": "ecl3.dax/21"}), encoding="utf-8")
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": [TEXTS[0]]}])
    out = out_of(root)
    gate(install, [run], out, "--ecl-block-map", str(mapfile))
    assert load(out)["gate"]["distinct_exact_strings"] == 1


def test_ecl_map_not_json_is_refused(tmp_path, capsys):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": [TEXTS[0]]}])
    mapfile = root / "map.json"
    mapfile.write_text("{not json", encoding="utf-8")
    out = out_of(root)
    assert gate(install, [run], out, "--ecl-block-map", str(mapfile)) == 2
    assert "not valid JSON" in capsys.readouterr().err
    assert not out.exists()


def test_ecl_map_key_must_be_geo(tmp_path, capsys):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": [TEXTS[0]]}])
    mapfile = root / "map.json"
    mapfile.write_text(json.dumps({"ECL2.DAX/20": "ECL2.DAX/20"}), encoding="utf-8")
    assert gate(install, [run], out_of(root), "--ecl-block-map", str(mapfile)) == 2
    assert "key is not GEO" in capsys.readouterr().err


def test_ecl_map_value_must_be_ecl(tmp_path, capsys):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": [TEXTS[0]]}])
    mapfile = root / "map.json"
    mapfile.write_text(json.dumps({"GEO2.DAX/20": "GEO2.DAX/20"}), encoding="utf-8")
    assert gate(install, [run], out_of(root), "--ecl-block-map", str(mapfile)) == 2
    assert "value is not ECL" in capsys.readouterr().err


# --------------------------------------------------------------------------
# Refusals and outputs
# --------------------------------------------------------------------------

def _simple_run(root: Path) -> tuple[Path, Path]:
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": [TEXTS[0]]}])
    return install, run


def test_refuses_out_inside_run_folder(tmp_path, capsys):
    root = sandbox(tmp_path)
    install, run = _simple_run(root)
    before = snapshot(run)
    assert gate(install, [run], run / "gate") == 2
    assert "inside a run folder" in capsys.readouterr().err
    assert snapshot(run) == before


def test_refuses_out_without_data_ancestor(tmp_path, capsys):
    root = sandbox(tmp_path)
    install, run = _simple_run(root)
    out = tmp_path / "gate-no-data"
    assert gate(install, [run], out) == 2
    assert "ancestor folder named data" in capsys.readouterr().err
    assert not out.exists()


def test_refuses_out_inside_install(tmp_path, capsys):
    root = sandbox(tmp_path)
    install, run = _simple_run(root)
    assert gate(install, [run], install / "gate") == 2
    assert "must not be inside" in capsys.readouterr().err
    assert not (install / "gate").exists()


def test_refuses_out_that_is_a_file(tmp_path, capsys):
    root = sandbox(tmp_path)
    install, run = _simple_run(root)
    target = root / "a-file"
    target.write_text("x", encoding="utf-8")
    assert gate(install, [run], target) == 2
    assert "is a file" in capsys.readouterr().err


def test_refuses_run_without_events_json(tmp_path, capsys):
    root = sandbox(tmp_path)
    install, run = _simple_run(root)
    (run / "events.json").unlink()
    assert gate(install, [run], out_of(root)) == 2
    assert "events.json not found" in capsys.readouterr().err


def test_refuses_run_with_wrong_schema(tmp_path, capsys):
    root = sandbox(tmp_path)
    install, run = _simple_run(root)
    (run / "events.json").write_text(json.dumps({"schema": "other"}), encoding="utf-8")
    assert gate(install, [run], out_of(root)) == 2
    assert "not an event-probe run" in capsys.readouterr().err


def test_refuses_duplicate_run_names(tmp_path, capsys):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    cell = {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": [TEXTS[0]]}
    run_a = make_run(root / "a", "same", [cell])
    run_b = make_run(root / "b", "same", [cell])
    assert gate(install, [run_a, run_b], out_of(root)) == 2
    assert "distinct names" in capsys.readouterr().err


def test_refuses_zero_min_overlap(tmp_path):
    root = sandbox(tmp_path)
    install, run = _simple_run(root)
    assert gate(install, [run], out_of(root), "--min-overlap", "0") == 2


def test_refuses_missing_install(tmp_path, capsys):
    root = sandbox(tmp_path)
    _install, run = _simple_run(root)
    assert gate(root / "nowhere", [run], out_of(root)) == 2
    assert "install folder not found" in capsys.readouterr().err


def test_run_argument_is_required(tmp_path):
    root = sandbox(tmp_path)
    install, _run = _simple_run(root)
    with pytest.raises(SystemExit):
        g.main(["--install", str(install), "--out", str(out_of(root))])


def test_run_folder_is_never_written(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, TEXTS[:3])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0,
         "texts": TEXTS[:2]},
        {"index": 2, "block": "GEO2.DAX/20", "x": 2, "y": 0, "facing": 0, "dumps": "none"}])
    before = snapshot(run)
    gate(install, [run], out_of(root))
    assert snapshot(run) == before


def test_install_is_never_written(tmp_path):
    root = sandbox(tmp_path)
    install, run = _simple_run(root)
    before = snapshot(install)
    gate(install, [run], out_of(root))
    assert snapshot(install) == before


def test_output_is_deterministic(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, TEXTS[:4])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": TEXTS[:2]},
        {"index": 2, "block": "GEO2.DAX/20", "x": 2, "y": 0, "facing": 0,
         "texts": [TEXTS[2], TEXTS[3].lower()]}])
    out1, out2 = out_of(root, "g1"), out_of(root, "g2")
    gate(install, [run], out1)
    gate(install, [run], out2)
    for name in ("text-gate.json", "text-gate.md"):
        assert (out1 / name).read_bytes() == (out2 / name).read_bytes()


def test_json_schema_and_flags(tmp_path):
    root = sandbox(tmp_path)
    install, run = _simple_run(root)
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    assert doc["schema"] == "openua.por-text-gate"
    assert doc["version"] == 1
    assert doc["status"] == "observation-only"
    assert doc["playable"] is False
    assert doc["accepted"] is False
    assert doc["gate"]["required_strings"] == 20
    assert doc["gate"]["required_cells"] == 5


def test_json_has_no_absolute_paths(tmp_path):
    root = sandbox(tmp_path)
    install, run = _simple_run(root)
    out = out_of(root)
    gate(install, [run], out)
    text = (out / "text-gate.json").read_text(encoding="utf-8")
    assert str(tmp_path) not in text
    assert str(root) not in text


def test_matched_strings_are_capped_in_markdown(tmp_path):
    root = sandbox(tmp_path)
    long_text = ("ABCDEFGHIJ " * 7).rstrip()
    assert len(long_text) > 60
    install = base_install(root, [long_text])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": [long_text]}])
    out = out_of(root)
    gate(install, [run], out)
    md = (out / "text-gate.md").read_text(encoding="utf-8")
    assert long_text not in md
    assert long_text[:60] in md
    assert "(%d chars; 60 shown)" % len(long_text) in md
    assert load(out)["strings"][0]["text"] == long_text


def test_framing_of_matched_payload_is_reported(tmp_path):
    root = sandbox(tmp_path)
    install, run = _simple_run(root)
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    src = doc["strings"][0]["sources"][0]
    assert src["framing"] in ("conservative", "spec-menus-only")
    assert src["framing"] != "unknown"
    assert doc["gate_verdict_detail"]["strings_by_framing"] == {src["framing"]: 1}
    assert "Framings of the matched payloads" in (out / "text-gate.md").read_text(
        encoding="utf-8")


def test_caveats_state_hypothesis_and_framing(tmp_path):
    root = sandbox(tmp_path)
    install, run = _simple_run(root)
    out = out_of(root)
    gate(install, [run], out)
    md = (out / "text-gate.md").read_text(encoding="utf-8")
    assert "HYPOTHESES" in md
    assert "1471 of 1656" in md
    assert "spec-menus" in md


def test_main_prints_verdict_and_returns_zero(tmp_path, capsys):
    root = sandbox(tmp_path)
    install, run = _simple_run(root)
    assert gate(install, [run], out_of(root)) == 0
    text = capsys.readouterr().out
    assert "verdict gate-not-met" in text
    assert "have 1 of 20" in text
    assert "wrote text-gate.json" in text


# --------------------------------------------------------------------------
# Full vs fragment, strict verdict (full strings only)
# --------------------------------------------------------------------------

def sized(n: int, tag: str) -> str:
    """Uppercase text of exactly ``n`` characters, distinct per ``tag``."""
    return (("%s WORDS " % tag) * 12)[:n]


def by_text(doc: dict) -> dict:
    return {s["text"]: s for s in doc["strings"]}


def verdict_lines(out: Path) -> list[str]:
    lines = (out / "text-gate.md").read_text(encoding="utf-8").splitlines()
    return [ln for ln in lines if ln.startswith("**Verdict")]


def test_full_match_of_forty_chars_is_full(tmp_path):
    root = sandbox(tmp_path)
    t = sized(40, "ALPHA")
    install = base_install(root, [t])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": [t]}])
    out = out_of(root)
    assert gate(install, [run], out) == 0
    doc = load(out)
    s = doc["strings"][0]
    assert (s["text_length"], s["overlap"], s["match"]) == (40, 40, "full")
    assert s["full_cells"] == ["run1#1"]
    assert s["full_cell_count"] == 1
    assert doc["gate"]["distinct_exact_strings_full"] == 1
    assert doc["gate"]["distinct_exact_strings_fragment_only"] == 0
    assert doc["cells"][0]["exact_matches"] == [
        {"text": t, "text_length": 40, "overlap": 40, "match": "full"}]


def test_ram_run_longer_than_decode_containing_it_is_full(tmp_path):
    root = sandbox(tmp_path)
    t = sized(40, "BRAVO")
    install = base_install(root, [t])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0,
         "texts": ["RECORD HEADER " + t]}])
    out = out_of(root)
    gate(install, [run], out)
    s = load(out)["strings"][0]
    assert (s["text"], s["overlap"], s["text_length"], s["match"]) == (t, 40, 40, "full")


def test_twelve_char_piece_of_sixty_char_decode_is_fragment(tmp_path):
    root = sandbox(tmp_path)
    t = sized(60, "GOLDEN")
    install = base_install(root, [t])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0,
         "texts": [t[20:32]]}])
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    s = doc["strings"][0]
    assert s["text"] == t
    assert (s["text_length"], s["overlap"], s["match"]) == (60, 12, "fragment")
    assert s["full_cells"] == [] and s["full_cell_count"] == 0
    assert doc["cells"][0]["exact_matches"] == [
        {"text": t, "text_length": 60, "overlap": 12, "match": "fragment"}]
    assert doc["gate"]["distinct_exact_strings_full"] == 0
    assert doc["gate"]["distinct_exact_strings_fragment_only"] == 1


def test_one_character_short_of_the_decode_is_still_fragment(tmp_path):
    root = sandbox(tmp_path)
    t = sized(60, "HOTEL")
    install = base_install(root, [t])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0,
         "texts": [t[:59]]}])
    out = out_of(root)
    gate(install, [run], out)
    s = load(out)["strings"][0]
    assert (s["overlap"], s["text_length"], s["match"]) == (59, 60, "fragment")


def test_full_in_one_cell_and_fragment_in_another_is_full_with_best_overlap(tmp_path):
    root = sandbox(tmp_path)
    t = sized(60, "INDIA")
    install = base_install(root, [t])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0, "texts": [t[:12]]},
        {"index": 2, "block": "GEO2.DAX/20", "x": 2, "y": 0, "facing": 0, "texts": [t]}])
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    s = doc["strings"][0]
    assert (s["match"], s["overlap"], s["text_length"]) == ("full", 60, 60)
    assert s["cells"] == ["run1#1", "run1#2"]
    assert s["full_cells"] == ["run1#2"]
    assert s["full_cell_count"] == 1
    assert s["sources"][0]["match"] == "full" and s["sources"][0]["overlap"] == 60
    assert doc["gate"]["distinct_exact_strings_full"] == 1


def _fragment_only_install(root: Path, n_strings: int = 20):
    texts = [sized(60, "ROSTER%02d" % i) for i in range(n_strings)]
    install = base_install(root, texts)
    cells = []
    for n in range(1, 6):
        mine = [texts[i] for i in range(n_strings) if i % 5 == n - 1]
        cells.append({"index": n, "block": "GEO2.DAX/20", "x": n, "y": 0, "facing": 0,
                      "texts": [t[:12] for t in mine]})
    return texts, install, make_run(root / "runs", "run1", cells)


def test_strict_verdict_differs_from_loose_when_only_fragments_exist(tmp_path):
    root = sandbox(tmp_path)
    texts, install, run = _fragment_only_install(root)
    out = out_of(root)
    assert gate(install, [run], out) == 0
    doc = load(out)
    assert doc["gate"]["result"] == "gate-met"
    assert doc["gate"]["distinct_exact_strings"] == 20
    assert doc["gate"]["distinct_cells"] == 5
    assert doc["gate"]["distinct_exact_strings_full"] == 0
    assert doc["gate"]["distinct_exact_strings_fragment_only"] == 20
    st = doc["gate"]["strict"]
    assert st["label"] == "strict (full strings only)"
    assert st["result"] == "gate-not-met"
    assert st["distinct_exact_strings"] == 0
    assert st["distinct_cells"] == 0
    assert "have 0 of 20 distinct full strings" in st["reason"]
    v = verdict_lines(out)
    assert v[0].startswith("**Verdict: `gate-met`**")
    assert v[1].startswith("**Verdict, strict (full strings only): `gate-not-met`**")


def test_strict_cell_count_ignores_cells_that_hold_only_fragments(tmp_path):
    root = sandbox(tmp_path)
    texts = [sized(60, "LEDGER%02d" % i) for i in range(20)]
    install = base_install(root, texts)
    cells = [{"index": n, "block": "GEO2.DAX/20", "x": n, "y": 0, "facing": 0,
              "texts": texts[(n - 1) * 5:n * 5]} for n in range(1, 5)]
    # Cell 5 holds only a fragment of texts[0], which is full in cell 1.
    cells.append({"index": 5, "block": "GEO2.DAX/20", "x": 5, "y": 0, "facing": 0,
                  "texts": [texts[0][:12]]})
    out = out_of(root)
    run = make_run(root / "runs", "run1", cells)
    gate(install, [run], out)
    doc = load(out)
    assert doc["gate"]["distinct_cells"] == 5
    assert doc["gate"]["result"] == "gate-met"
    st = doc["gate"]["strict"]
    assert st["distinct_exact_strings"] == 20
    assert st["distinct_cells"] == 4
    assert st["result"] == "gate-not-met"
    assert "have 20 of 20 distinct full strings from 4 of 5" in st["reason"]
    s = by_text(doc)[texts[0]]
    assert (s["cell_count"], s["full_cell_count"]) == (2, 1)
    assert s["cells"] == ["run1#1", "run1#5"]
    assert s["full_cells"] == ["run1#1"]
    assert s["match"] == "full"


def test_strict_verdict_met_with_twenty_full_strings_in_five_cells(tmp_path):
    root = sandbox(tmp_path)
    texts = [sized(60, "MIKE%02d" % i) for i in range(20)]
    install = base_install(root, texts)
    cells = [{"index": n, "block": "GEO2.DAX/20", "x": n, "y": 0, "facing": 0,
              "texts": texts[(n - 1) * 4:n * 4]} for n in range(1, 6)]
    out = out_of(root)
    gate(install, [make_run(root / "runs", "run1", cells)], out)
    doc = load(out)
    assert doc["gate"]["result"] == "gate-met"
    assert doc["gate"]["strict"]["result"] == "gate-met"
    assert doc["gate"]["strict"]["distinct_exact_strings"] == 20
    assert doc["gate"]["strict"]["distinct_cells"] == 5
    assert doc["gate"]["distinct_exact_strings_full"] == 20
    assert doc["gate"]["distinct_exact_strings_fragment_only"] == 0
    assert verdict_lines(out)[1].startswith(
        "**Verdict, strict (full strings only): `gate-met`**")


def test_markdown_puts_strict_line_directly_after_top_verdict(tmp_path):
    root = sandbox(tmp_path)
    _texts, install, run = _fragment_only_install(root)
    out = out_of(root)
    gate(install, [run], out)
    lines = (out / "text-gate.md").read_text(encoding="utf-8").splitlines()
    first = next(i for i, ln in enumerate(lines) if ln.startswith("**Verdict: "))
    second = next(i for i, ln in enumerate(lines) if ln.startswith("**Verdict, strict"))
    assert second - first == 2
    text = "\n".join(lines)
    assert "| distinct exact strings, full / fragment-only | 0 / 20 |" in text
    assert "| Match (overlap / length) |" in text
    assert "## Full vs fragment" in text


def test_output_with_full_and_fragment_matches_is_deterministic(tmp_path):
    root = sandbox(tmp_path)
    texts = [sized(60, "NOVA%02d" % i) for i in range(6)]
    install = base_install(root, texts)
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0,
         "texts": [texts[0], texts[1][:12]]},
        {"index": 2, "block": "GEO2.DAX/20", "x": 2, "y": 0, "facing": 0,
         "texts": [texts[2][5:20], texts[3]]},
    ])
    out1, out2 = out_of(root, "g1"), out_of(root, "g2")
    gate(install, [run], out1)
    gate(install, [run], out2)
    for name in ("text-gate.json", "text-gate.md"):
        assert (out1 / name).read_bytes() == (out2 / name).read_bytes()
    doc = load(out1)
    assert by_text(doc)[texts[1]]["match"] == "fragment"
    assert by_text(doc)[texts[0]]["match"] == "full"


def test_existing_top_level_gate_keys_are_unchanged(tmp_path):
    root = sandbox(tmp_path)
    _texts, install, run = _fragment_only_install(root)
    out = out_of(root)
    gate(install, [run], out)
    keys = set(load(out)["gate"])
    assert {"result", "required_strings", "required_cells", "distinct_exact_strings",
            "distinct_cells", "reason", "min_overlap"} <= keys
    assert {"distinct_exact_strings_full", "distinct_exact_strings_fragment_only",
            "strict"} <= keys


# --------------------------------------------------------------------------
# Cell independence: is the string's RAM evidence already in the BEFORE dump?
# --------------------------------------------------------------------------

def _by_string(doc: dict) -> dict:
    return {s["text"]: s for s in doc["strings"]}


def test_string_on_screen_before_entry_is_flagged_and_not_new(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0,
         "texts": [TEXTS[0]], "before_texts": [TEXTS[0]]}])
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    s = _by_string(doc)[TEXTS[0]]
    assert s["present_before_entry"] is True
    assert s["cells_where_new"] == 0
    assert s["new_cells"] == []
    cell = doc["cells"][0]
    assert cell["present_before_strings"] == [TEXTS[0]]
    assert cell["new_text_strings"] == []
    assert doc["gate"]["distinct_cells_with_new_text"] == 0
    # The existing count is unchanged: the string is still a counted exact string.
    assert doc["gate"]["distinct_exact_strings"] == 1
    assert doc["gate"]["distinct_cells"] == 1


def test_string_only_after_entry_is_counted_as_new(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0,
         "texts": [TEXTS[0]]}])
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    s = _by_string(doc)[TEXTS[0]]
    assert s["present_before_entry"] is False
    assert s["cells_where_new"] == 1
    assert s["new_cells"] == ["run1#1"]
    cell = doc["cells"][0]
    assert cell["new_text_strings"] == [TEXTS[0]]
    assert cell["present_before_strings"] == []
    assert doc["gate"]["distinct_cells_with_new_text"] == 1


def test_mix_of_present_before_and_new_text_in_one_cell(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0], TEXTS[1]])
    run = make_run(root / "runs", "run1", [
        # Cell 1: A was on screen before entry, B only appears after entry.
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0,
         "texts": [TEXTS[0], TEXTS[1]], "before_texts": [TEXTS[0]]},
        # Cell 2: only A, and it was on screen before entry.
        {"index": 2, "block": "GEO2.DAX/20", "x": 2, "y": 0, "facing": 0,
         "texts": [TEXTS[0]], "before_texts": [TEXTS[0]]},
    ])
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    rows = _by_string(doc)
    assert rows[TEXTS[0]]["present_before_entry"] is True
    assert rows[TEXTS[0]]["cells_where_new"] == 0
    assert rows[TEXTS[1]]["present_before_entry"] is False
    assert rows[TEXTS[1]]["cells_where_new"] == 1
    assert rows[TEXTS[1]]["new_cells"] == ["run1#1"]
    cells = {c["cell"]: c for c in doc["cells"]}
    assert cells["run1#1"]["new_text_strings"] == [TEXTS[1]]
    assert cells["run1#1"]["present_before_strings"] == [TEXTS[0]]
    assert cells["run1#2"]["new_text_strings"] == []
    # One of the two contributing cells has new text; the verdict counts are unchanged.
    assert doc["gate"]["distinct_cells_with_new_text"] == 1
    assert doc["gate"]["distinct_cells"] == 2
    assert doc["gate"]["distinct_exact_strings"] == 2


def test_string_present_before_in_one_cell_but_new_in_another_is_not_present_before(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0,
         "texts": [TEXTS[0]], "before_texts": [TEXTS[0]]},
        {"index": 2, "block": "GEO2.DAX/20", "x": 2, "y": 0, "facing": 0,
         "texts": [TEXTS[0]]},
    ])
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    s = _by_string(doc)[TEXTS[0]]
    assert s["cell_count"] == 2
    assert s["present_before_entry"] is False
    assert s["cells_where_new"] == 1
    assert s["new_cells"] == ["run1#2"]
    assert doc["gate"]["distinct_cells_with_new_text"] == 1


def test_new_text_in_an_ineligible_cell_is_not_counted(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0,
         "texts": [TEXTS[0]], "status": "failed", "reason": "synthetic"}])
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    assert doc["gate"]["distinct_exact_strings"] == 0
    assert doc["gate"]["distinct_cells_with_new_text"] == 0
    assert doc["strings"] == []


def test_cell_independence_section_is_in_markdown(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0], TEXTS[1]])
    run = make_run(root / "runs", "run1", [
        {"index": 1, "block": "GEO2.DAX/20", "x": 1, "y": 0, "facing": 0,
         "texts": [TEXTS[0], TEXTS[1]], "before_texts": [TEXTS[0]]}])
    out = out_of(root)
    gate(install, [run], out)
    text = (out / "text-gate.md").read_text(encoding="utf-8")
    assert "## Cell independence" in text
    assert "distinct cells with new text" in text
    assert "- Distinct cells with new text: 1 of 1 contributing cells." in text
    section = text.split("## Cell independence", 1)[1].split("## Full vs fragment", 1)[0]
    assert "| %s |" % TEXTS[1] in section and "| yes |" in section
    assert "| no |" in section


# --------------------------------------------------------------------------
# Cross-cell identity: RAM offsets, cell-independent share, area-wide trigger flag
# --------------------------------------------------------------------------

def _cells_with(texts_at: list[tuple[int, list[str], list[int]]]) -> list[dict]:
    """texts_at: (cell index, texts, explicit AFTER offsets) per cell, all GEO2.DAX/20."""
    return [{"index": n, "block": "GEO2.DAX/20", "x": n, "y": 0, "facing": 0,
             "texts": texts, "text_at": offs} for n, texts, offs in texts_at]


def test_area_wide_stats_flags_nine_of_ten_at_one_offset():
    # 9 of 10 cells (90%) at one offset: flagged. 8 of 10 (80%): not flagged.
    nine = {0x5000: {"c%d" % i for i in range(9)}, 0x6000: {"c9"}}
    eight = {0x5000: {"c%d" % i for i in range(8)}, 0x6000: {"c8", "c9"}}
    assert g.area_wide_stats(nine)["likely_area_wide_trigger"] is True
    assert g.area_wide_stats(nine)["cell_independent_share"] == 0.9
    assert g.area_wide_stats(eight)["likely_area_wide_trigger"] is False
    assert g.area_wide_stats(eight)["cell_independent_share"] == 0.8


def test_area_wide_needs_at_least_three_cells():
    two = {0x5000: {"a", "b"}}
    stats = g.area_wide_stats(two)
    assert stats["likely_area_wide_trigger"] is False
    assert stats["cell_independent_share"] == 1.0
    assert stats["ram_offsets_seen"] == 1


def test_same_string_at_same_offset_in_five_cells_is_flagged(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", _cells_with(
        [(n, [TEXTS[0]], [0x5000]) for n in range(1, 6)]))
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    s = _by_string(doc)[TEXTS[0]]
    assert s["cell_count"] == 5
    assert s["ram_offsets_seen"] == 1
    assert s["most_common_offset"] == 0x5000
    assert s["cell_independent_share"] == 1.0
    assert s["likely_area_wide_trigger"] is True
    assert doc["gate"]["strings_likely_area_wide"] == 1
    assert doc["gate"]["distinct_cells_excluding_area_wide"] == 0
    # The verdict is untouched: still one string and five cells contribute.
    assert doc["gate"]["distinct_exact_strings"] == 1
    assert doc["gate"]["distinct_cells"] == 5


def test_same_string_at_five_different_offsets_is_not_flagged(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", _cells_with(
        [(n, [TEXTS[0]], [0x5000 + n * 0x200]) for n in range(1, 6)]))
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    s = _by_string(doc)[TEXTS[0]]
    assert s["cell_count"] == 5
    assert s["ram_offsets_seen"] == 5
    assert s["cell_independent_share"] == 0.2
    assert s["likely_area_wide_trigger"] is False
    assert doc["gate"]["strings_likely_area_wide"] == 0
    assert doc["gate"]["distinct_cells_excluding_area_wide"] == 5


def test_same_string_in_two_cells_at_one_offset_is_not_flagged(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", _cells_with(
        [(1, [TEXTS[0]], [0x5000]), (2, [TEXTS[0]], [0x5000])]))
    out = out_of(root)
    gate(install, [run], out)
    s = _by_string(load(out))[TEXTS[0]]
    assert s["cell_count"] == 2
    assert s["cell_independent_share"] == 1.0
    assert s["likely_area_wide_trigger"] is False


def test_mixed_area_wide_and_independent_strings(tmp_path):
    # TEXTS[0]: same offset in six cells (flagged). TEXTS[1]: a different offset per cell,
    # in cells 1-5 only (not flagged). Cell 6 holds only the flagged string, so it is excluded.
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0], TEXTS[1]])
    cells = [(n, [TEXTS[0], TEXTS[1]], [0x5000, 0x5100 + n * 0x200]) for n in range(1, 6)]
    cells.append((6, [TEXTS[0]], [0x5000]))
    run = make_run(root / "runs", "run1", _cells_with(cells))
    out = out_of(root)
    gate(install, [run], out)
    doc = load(out)
    by = _by_string(doc)
    assert by[TEXTS[0]]["cell_count"] == 6
    assert by[TEXTS[0]]["likely_area_wide_trigger"] is True
    assert by[TEXTS[1]]["cell_count"] == 5
    assert by[TEXTS[1]]["ram_offsets_seen"] == 5
    assert by[TEXTS[1]]["likely_area_wide_trigger"] is False
    assert doc["gate"]["distinct_cells"] == 6
    assert doc["gate"]["strings_likely_area_wide"] == 1
    assert doc["gate"]["distinct_cells_excluding_area_wide"] == 5


def test_offset_is_first_byte_of_matched_text_not_run_start(tmp_path):
    # The changed run begins with printable bytes that precede the text. The recorded
    # offset is the text's own first byte, so five cells give one offset (0x5006).
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", _cells_with(
        [(n, ["XXXXXX" + TEXTS[0]], [0x5000]) for n in range(1, 6)]))
    out = out_of(root)
    gate(install, [run], out)
    s = _by_string(load(out))[TEXTS[0]]
    assert s["most_common_offset"] == 0x5006
    assert s["ram_offsets"] == [{"offset": 0x5006, "cells": 5}]
    assert s["likely_area_wide_trigger"] is True


def test_cross_cell_section_is_in_markdown(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", _cells_with(
        [(n, [TEXTS[0]], [0x5000]) for n in range(1, 6)]))
    out = out_of(root)
    gate(install, [run], out)
    text = (out / "text-gate.md").read_text(encoding="utf-8")
    assert "## Cross-cell identity" in text
    section = text.split("## Cross-cell identity", 1)[1].split("## Full vs fragment", 1)[0]
    assert "- Strings flagged as a shared RAM slot (not proof of one trigger): 1 of 1." in section
    assert "- Distinct cells excluding area-wide strings: 0 of 5 contributing cells." in section
    assert "| %s |" % TEXTS[0] in section and "| yes |" in section
    assert "distinct cells excluding area-wide strings" in text


# --------------------------------------------------------------------------
# T3.11: shared RAM slot key, deprecated alias, cell string-set identity
# --------------------------------------------------------------------------

def test_shared_ram_slot_is_the_flag_and_alias_has_same_value():
    nine = {0x5000: {"c%d" % i for i in range(9)}, 0x6000: {"c9"}}
    eight = {0x5000: {"c%d" % i for i in range(8)}, 0x6000: {"c8", "c9"}}
    for offsets, want in ((nine, True), (eight, False)):
        stats = g.area_wide_stats(offsets)
        assert stats["shared_ram_slot"] is want
        assert stats["likely_area_wide_trigger"] is want
        assert stats["shared_ram_slot"] == stats["likely_area_wide_trigger"]


def test_shared_ram_slot_key_is_in_json_and_alias_matches(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", _cells_with(
        [(n, [TEXTS[0]], [0x5000]) for n in range(1, 6)]))
    out = out_of(root)
    gate(install, [run], out)
    s0 = _by_string(load(out))[TEXTS[0]]
    assert s0["shared_ram_slot"] is True
    assert s0["likely_area_wide_trigger"] is True
    # The verdict and the existing gate numbers are untouched by the rename.
    assert load(out)["gate"]["strings_likely_area_wide"] == 1
    assert load(out)["gate"]["distinct_cells_excluding_area_wide"] == 0


def test_markdown_uses_shared_ram_slot_wording_not_area_wide_trigger(tmp_path):
    root = sandbox(tmp_path)
    install = base_install(root, [TEXTS[0]])
    run = make_run(root / "runs", "run1", _cells_with(
        [(n, [TEXTS[0]], [0x5000]) for n in range(1, 6)]))
    out = out_of(root)
    gate(install, [run], out)
    text = (out / "text-gate.md").read_text(encoding="utf-8")
    assert "shared RAM slot (not proof of one trigger)" in text
    assert "`likely area-wide trigger`" not in text
    assert "is a DEPRECATED alias of `shared_ram_slot`" in text


def _identity_run(tmp_path, cell_texts: list, extra_cells: list = None):
    """cell_texts: one list of texts per eligible cell (index 1..n). Offsets are distinct per
    text so the RAM-slot metrics do not interfere. Returns (out, doc)."""
    root = sandbox(tmp_path)
    install = base_install(root, TEXTS[:5])
    cells = []
    for n, texts in enumerate(cell_texts, 1):
        cells.append((n, texts, [0x5000 + TEXTS.index(t) * 0x100 for t in texts]))
    run_cells = _cells_with(cells)
    for c in (extra_cells or []):
        run_cells.append(c)
    run = make_run(root / "runs", "run1", run_cells)
    out = out_of(root)
    gate(install, [run], out)
    return out, load(out)


def test_identity_all_cells_same_set_is_one(tmp_path):
    same = [TEXTS[0], TEXTS[1]]
    _out, doc = _identity_run(tmp_path, [same] * 5)
    gate_doc = doc["gate"]
    assert gate_doc["distinct_cells"] == 5
    assert gate_doc["cell_string_set_identity"] == 1.0
    assert gate_doc["distinct_string_sets"] == 1
    assert gate_doc["most_common_string_set_cells"] == 5


def test_identity_all_cells_different_sets(tmp_path):
    cell_texts = [[TEXTS[i]] for i in range(5)]
    _out, doc = _identity_run(tmp_path, cell_texts)
    gate_doc = doc["gate"]
    assert gate_doc["distinct_cells"] == 5
    assert gate_doc["cell_string_set_identity"] == 0.2
    assert gate_doc["distinct_string_sets"] == 5
    assert gate_doc["most_common_string_set_cells"] == 1


def test_identity_mix_counts_sets_not_order(tmp_path):
    # Cells 1, 2, 3 and 5 hold {T0, T1} (cell 5 in the other order); cell 4 holds {T0}.
    cell_texts = [[TEXTS[0], TEXTS[1]], [TEXTS[0], TEXTS[1]], [TEXTS[0], TEXTS[1]],
                  [TEXTS[0]], [TEXTS[1], TEXTS[0]]]
    _out, doc = _identity_run(tmp_path, cell_texts)
    gate_doc = doc["gate"]
    assert gate_doc["distinct_cells"] == 5
    assert gate_doc["cell_string_set_identity"] == 0.8
    assert gate_doc["distinct_string_sets"] == 2
    assert gate_doc["most_common_string_set_cells"] == 4


def test_identity_excludes_ineligible_cell(tmp_path):
    # Five eligible cells share {T0, T1}. A failed cell holds {T2}: it is not a contributing
    # cell, so it must not lower identity or add a distinct set.
    same = [TEXTS[0], TEXTS[1]]
    failed = {"index": 9, "block": "GEO2.DAX/20", "x": 9, "y": 0, "facing": 0,
              "texts": [TEXTS[2]], "text_at": [0x5000 + 2 * 0x100],
              "status": "failed", "reason": "approach-readback"}
    _out, doc = _identity_run(tmp_path, [same] * 5, extra_cells=[failed])
    gate_doc = doc["gate"]
    assert doc["counts"]["cells_gate_eligible"] == 5
    assert gate_doc["distinct_cells"] == 5
    assert gate_doc["cell_string_set_identity"] == 1.0
    assert gate_doc["distinct_string_sets"] == 1
    assert gate_doc["most_common_string_set_cells"] == 5


def test_identity_section_is_in_markdown(tmp_path):
    same = [TEXTS[0], TEXTS[1]]
    out, _doc = _identity_run(tmp_path, [same] * 4 + [[TEXTS[0]]])
    text = (out / "text-gate.md").read_text(encoding="utf-8")
    assert "## Cell string-set identity" in text
    section = text.split("## Cell string-set identity", 1)[1].split("## Full vs fragment", 1)[0]
    assert ("- Cell string-set identity: 0.8000 (4 of 5 contributing cells hold the most common "
            "set); distinct string sets: 2.") in section

