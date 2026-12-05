"""T-Q11: the read-only data/work hygiene census (tools/gfx_q11_hygiene.py).

Synthetic trees (tmp_path) pin every rule; one real-tree check runs read-only on data/work and skips
when that folder is absent. Nothing here writes under data/work."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_q11_hygiene as hy  # noqa: E402


def _write(path: Path, text: str = "x") -> None:
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_text(text, encoding="utf-8")


def _tree(tmp_path: Path) -> tuple[Path, Path]:
	"""A fake repo root (docs/, tools/, tests/) and a fake data/work beside it."""
	root = tmp_path / "repo"
	work = root / "data" / "work"
	_write(root / "docs" / "por-conversion-plan.md",
		"log: `data\\work\\alpha` and `data\\work\\frua-dos-backup-T15a` .. `-r2`\n")
	_write(root / "docs" / "gfx-x.md", "run in data/work/beta-run/ ; cited by name\n")
	_write(root / "docs" / "gfx-plan-q.md", "excluded: data/work/excluded-by-plan\n")
	_write(root / "tools" / "gen.py", 'ap.add_argument("--out", default="data/work/gamma")\n')
	_write(root / "tools" / "reader.py", "loads data/work/delta-reader for a table\n")
	_write(root / "tests" / "test_x.py", "pass\n")
	for name in ("alpha", "beta-run", "gamma", "delta-reader", "epsilon", "excluded-by-plan",
		"frua-dos-backup-T15a", "frua-dos-backup-T15a-r2", "frua-dos-backup-T15a-r3",
		"frua-dos-backup-T14h", "frua-dos-backup-T14h-r2", "tmpabcdef12", "openua-build",
		"frua-dos-shots", "full-suite-20261125.txt"):
		target = work / name
		if name.endswith(".txt"):
			_write(target, "log\n")
		else:
			_write(target / "f.bin", "abc")
	_write(work / "frua-dos-backup-T14h.sha256", "hash\n")
	return root, work


def _classes(entries) -> dict[str, str]:
	return {e.name: e.cls for e in entries}


def test_path_token_respects_the_name_boundary():
	names = {"frua-dos-backup-T14", "frua-dos-backup-T14b"}
	all_names, bare = hy.citable_names(sorted(names))
	assert hy.tokens_of("data\\work\\frua-dos-backup-T14b\\x", all_names, bare) == {"frua-dos-backup-T14b"}
	assert hy.tokens_of("bare frua-dos-backup-T14 here", all_names, bare) == {"frua-dos-backup-T14"}


def test_bare_form_needs_a_hyphen_and_six_characters():
	names = ["scratch", "gfx-p11", "pins"]
	all_names, bare = hy.citable_names(names)
	assert hy.tokens_of("the scratch pins and gfx-p11 pad", all_names, bare) == {"gfx-p11"}
	assert hy.tokens_of("path data/work/scratch", all_names, bare) == {"scratch"}


def test_range_form_expands_to_the_restore_points():
	text = "backups `data\\work\\frua-dos-backup-T15a` .. `-r3` (6 stops)"
	assert hy.expanded_range_names(text) == {
		"frua-dos-backup-T15a", "frua-dos-backup-T15a-r2", "frua-dos-backup-T15a-r3"}


def test_writer_hint_separates_outputs_from_readers():
	assert hy.WRITER_HINT_RE.search('  --out data/work/por-ecl-opcodes')
	assert hy.WRITER_HINT_RE.search('OUT_DIR = "data/work/x"')
	assert not hy.WRITER_HINT_RE.search("loads data/work/delta-reader for a table")


def test_classes_on_a_synthetic_tree(tmp_path):
	root, work = _tree(tmp_path)
	entries = hy.build_table(work, root)
	c = _classes(entries)
	assert c["alpha"] == "keep" and "por-conversion-plan" in next(e for e in entries if e.name == "alpha").basis
	assert c["beta-run"] == "keep"                       # cited by a gfx-* doc
	assert c["excluded-by-plan"] == "prune-candidate"     # docs/gfx-plan-q.md is not a citation source
	assert c["gamma"] == "regenerable"                   # named on an --out line
	assert c["delta-reader"] == "prune-candidate"        # named only as a reader
	assert c["epsilon"] == "prune-candidate"             # orphan
	assert c["frua-dos-backup-T15a"] == "keep"           # range form, base
	assert c["frua-dos-backup-T15a-r2"] == "keep"        # range form, restore point 2
	assert c["frua-dos-backup-T15a-r3"] == "prune-candidate"  # past the range, uncited
	assert c["frua-dos-backup-T14h"] == "keep"           # uncited base: kept for the user to confirm
	assert c["frua-dos-backup-T14h-r2"] == "prune-candidate"
	assert c["frua-dos-backup-T14h.sha256"] == "keep"    # companion follows its base's class
	assert c["tmpabcdef12"] == "prune-candidate"
	assert c["openua-build"] == "regenerable"            # override: build output
	assert c["full-suite-20261125.txt"] == "regenerable"
	assert c["frua-dos-shots"] == "keep"                 # unique evidence


def test_companion_follows_a_pruned_base(tmp_path):
	root, work = _tree(tmp_path)
	_write(work / "frua-dos-backup-T14h-r2.sha256", "hash\n")
	entries = hy.build_table(work, root)
	by = {e.name: e for e in entries}
	assert by["frua-dos-backup-T14h-r2.sha256"].cls == "prune-candidate"


def test_scan_writes_nothing_under_work(tmp_path):
	root, work = _tree(tmp_path)

	def snapshot():
		return sorted((str(p.relative_to(work)), p.stat().st_size, p.stat().st_mtime_ns)
			for p in work.rglob("*"))

	before = snapshot()
	hy.build_table(work, root)
	assert snapshot() == before


def test_markdown_and_text_render_have_totals(tmp_path):
	root, work = _tree(tmp_path)
	entries = hy.build_table(work, root)
	md = hy.render(entries, markdown=True)
	assert md.splitlines()[0].startswith("| Folder |")
	txt = hy.render(entries, markdown=False)
	for cls in ("keep:", "regenerable:", "prune-candidate:", "frua-dos-backup-*:"):
		assert cls in txt
	assert "frua-dos-backup-*: 6 entries (5 folders, 1 files)" in txt


def test_cli_prints_the_table(tmp_path, capsys):
	root, work = _tree(tmp_path)
	assert hy.main(["--work", str(work)]) == 0
	out = capsys.readouterr().out
	assert "data/work top level:" in out


def test_real_work_tree_is_classified_without_writes():
	work = ROOT / "data" / "work"
	if not work.is_dir():
		pytest.skip("data/work is absent")
	backups_on_disk = sorted(p.name for p in work.glob("frua-dos-backup-*"))
	top_before = sorted((p.name, p.stat().st_mtime_ns) for p in work.iterdir())
	entries = hy.build_table(work)
	assert sorted(p.name for p in work.iterdir()) == [n for n, _ in top_before]
	assert sorted((p.name, p.stat().st_mtime_ns) for p in work.iterdir()) == top_before
	names = {e.name for e in entries}
	assert set(backups_on_disk) <= names
	for e in entries:
		assert e.cls in ("keep", "regenerable", "prune-candidate"), e.name
		assert e.basis, e.name
	c = _classes(entries)
	assert c.get("frua-dos-backup-T15a-r6", "keep") == "keep"   # cited by the plan's range form
	assert c.get("openua-build", "regenerable") == "regenerable"
	assert c.get("frua-dos-shots", "keep") == "keep"
	assert os.path.isdir(work)
