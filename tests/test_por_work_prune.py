"""Tests for tools/por_work_prune.py.

Every destructive case builds a fake data/work/por-survey under tmp_path with
controlled mtimes (os.utime). The one test that touches the real tree runs the
tool in dry-run mode only and checks that nothing changed; it is skipped when
data/work/por-survey does not exist (data/ is git-ignored).
"""
import io
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import por_work_prune as prune

BASE = 1_700_000_000
REPO = Path(__file__).resolve().parent.parent
REAL_ROOT = REPO / "data" / "work" / "por-survey"
REAL_TOOL = REPO / "tools" / "por_work_prune.py"


# --------------------------------------------------------------------------
# helpers


def make_root(tmp_path, base="tmp"):
    """Return data/work/por-survey under tmp_path, created empty."""
    root = tmp_path / base / "data" / "work" / "por-survey"
    root.mkdir(parents=True)
    return root


def build(root, items):
    """items: (name, is_dir, mtime). Folders hold one 1000-byte payload."""
    for name, is_dir, t in items:
        p = root / name
        if is_dir:
            p.mkdir()
            inner = p / "payload.bin"
            inner.write_bytes(b"x" * 1000)
            os.utime(inner, (t, t))
            os.utime(p, (t, t))
        else:
            p.write_bytes(b"y" * 500)
            os.utime(p, (t, t))
    return root


def write_docs(tmp_path, docs):
    """docs: {filename: text}. Returns the docs directory."""
    d = tmp_path / "docs"
    d.mkdir(exist_ok=True)
    for name, text in docs.items():
        (d / name).write_text(text, encoding="utf-8")
    return d


def invoke(*args):
    out, err = io.StringIO(), io.StringIO()
    code = prune.run(list(args), out=out, err=err)
    return code, out.getvalue(), err.getvalue()


def listing(root):
    """Snapshot every path under root: relative name, is-dir, size, mtime_ns."""
    snap = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for n in dirnames + filenames:
            p = os.path.join(dirpath, n)
            st = os.lstat(p)
            snap[os.path.relpath(p, root)] = (os.path.isdir(p), st.st_size, st.st_mtime_ns)
    return snap


def top_names(root):
    return set(os.listdir(root))


def symlink(target, link, is_dir):
    """Make a symlink; for a directory on Windows fall back to a junction
    (mklink /J needs no privilege). Skips the test if neither works."""
    try:
        os.symlink(target, link, target_is_directory=is_dir)
        return
    except (OSError, NotImplementedError) as exc:
        if is_dir and os.name == "nt":
            done = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                                  capture_output=True)
            if done.returncode == 0:
                return
        pytest.skip(f"cannot create symlink on this platform: {exc}")


@pytest.fixture
def survey(tmp_path):
    """Six entries, newest last: f1 < f2 < d3 < f4 < d5 < f6."""
    root = make_root(tmp_path)
    build(root, [
        ("f1", False, BASE + 100),
        ("f2", False, BASE + 200),
        ("d3", True, BASE + 300),
        ("f4", False, BASE + 400),
        ("d5", True, BASE + 500),
        ("f6", False, BASE + 600),
    ])
    return root


# --------------------------------------------------------------------------
# ranking and planning


def test_keep_newest_picks_top_n(survey):
    plan = prune.make_plan(str(survey), 2, [], None, False, 5000)
    assert [e.name for e in plan.kept] == ["f6", "d5"]
    assert sorted(e.name for e in plan.remove) == ["d3", "f1", "f2", "f4"]


def test_folder_rank_uses_newest_entry_inside(tmp_path):
    root = make_root(tmp_path)
    build(root, [("f1", False, BASE + 500), ("f2", False, BASE + 600)])
    d = root / "old-dir"
    d.mkdir()
    inner = d / "late.bin"
    inner.write_bytes(b"z" * 10)
    os.utime(inner, (BASE + 900, BASE + 900))  # newer than both files
    os.utime(d, (BASE + 1, BASE + 1))           # folder itself is ancient
    plan = prune.make_plan(str(root), 1, [], None, False, 5000)
    assert [e.name for e in plan.kept] == ["old-dir"]


def test_newest_mtime_cap_zero_uses_folder_own_time(tmp_path):
    d = tmp_path / "dir"
    d.mkdir()
    (d / "inner").write_bytes(b"a")
    os.utime(d / "inner", (BASE + 999, BASE + 999))
    os.utime(d, (BASE + 5, BASE + 5))
    assert prune.newest_mtime(str(d), 0) == BASE + 5
    assert prune.newest_mtime(str(d), 100) == BASE + 999


def test_protect_keeps_named_entry_regardless_of_rank(survey):
    plan = prune.make_plan(str(survey), 1, ["f1"], None, False, 5000)
    assert sorted(e.name for e in plan.kept) == ["f1", "f6"]
    assert "f1" not in [e.name for e in plan.remove]


def test_protect_missing_name_warns_and_does_not_fail(survey):
    code, out, err = invoke("--root", str(survey), "--keep", "2",
                            "--protect", "no-such-entry")
    assert code == 0
    assert "warning" in err and "no-such-entry" in err
    assert "dry-run:" in out


def test_protect_cited_keeps_cited_entries(tmp_path):
    root = make_root(tmp_path)
    build(root, [("cited-old", False, BASE + 100),
                 ("plain-old", False, BASE + 200),
                 ("newest", False, BASE + 300)])
    docs = write_docs(tmp_path, {"a.md": "see data/work/por-survey/cited-old/x"})
    plan = prune.make_plan(str(root), 1, [], str(docs), True, 5000)
    assert sorted(e.name for e in plan.kept) == ["cited-old", "newest"]
    assert [e.name for e in plan.remove] == ["plain-old"]


def test_cited_entries_not_protected_without_flag(tmp_path):
    root = make_root(tmp_path)
    build(root, [("cited-old", False, BASE + 100),
                 ("newest", False, BASE + 300)])
    docs = write_docs(tmp_path, {"a.md": "cited-old is here"})
    plan = prune.make_plan(str(root), 1, [], str(docs), False, 5000)
    assert [e.name for e in plan.remove] == ["cited-old"]
    assert plan.remove[0].cited_by == ["a.md"]


def test_report_marks_cited_entries_as_CITED(tmp_path):
    root = make_root(tmp_path)
    build(root, [("cited-old", False, BASE + 100),
                 ("newest", False, BASE + 300)])
    docs = write_docs(tmp_path, {"a.md": "cited-old"})
    code, out, _ = invoke("--root", str(root), "--keep", "1",
                          "--cited-docs", str(docs))
    assert code == 0
    assert "CITED by 1 doc(s): a.md" in out
    assert "1 of them cited by docs" in out


def test_cited_by_lists_first_three_and_count(tmp_path):
    root = make_root(tmp_path)
    build(root, [("shared", False, BASE + 100), ("newest", False, BASE + 300)])
    docs = write_docs(tmp_path, {f"d{i}.md": "shared" for i in range(1, 6)})
    plan = prune.make_plan(str(root), 1, [], str(docs), False, 5000)
    shared = plan.remove[0]
    assert len(shared.cited_by) == 5
    text = prune.cited_text(shared, True)
    assert text == "CITED by 5 doc(s): d1.md, d2.md, d3.md, ..."


def test_citation_match_is_whole_token(tmp_path):
    root = make_root(tmp_path)
    build(root, [("aprobe1", False, BASE + 100),
                 ("aprobe10", False, BASE + 200),
                 ("newest", False, BASE + 300)])
    docs = write_docs(tmp_path, {"a.md": "only aprobe10 is mentioned here"})
    plan = prune.make_plan(str(root), 1, [], str(docs), False, 5000)
    by_name = {e.name: e for e in plan.remove}
    assert by_name["aprobe1"].cited_by == []
    assert by_name["aprobe10"].cited_by == ["a.md"]


def test_index_file_is_never_an_entry(tmp_path):
    root = make_root(tmp_path)
    build(root, [("a", False, BASE + 100), ("b", False, BASE + 200)])
    (root / "PRUNED-20261119.md").write_text("old index", encoding="utf-8")
    os.utime(root / "PRUNED-20261119.md", (BASE + 9999, BASE + 9999))
    plan = prune.make_plan(str(root), 2, [], None, False, 5000)
    names = [e.name for e in plan.kept] + [e.name for e in plan.remove]
    assert "PRUNED-20261119.md" not in names
    assert sorted(names) == ["a", "b"]


def test_size_totals_match_files(survey):
    plan = prune.make_plan(str(survey), 2, [], None, False, 5000)
    removed_bytes = sum(e.size for e in plan.remove)
    expected = sum(500 if not e.is_dir else 1000 for e in plan.remove)
    assert removed_bytes == expected


# --------------------------------------------------------------------------
# dry-run and apply


def test_dry_run_deletes_nothing(survey):
    before = listing(survey)
    code, out, _ = invoke("--root", str(survey), "--keep", "2")
    assert code == 0
    assert listing(survey) == before
    assert "dry-run: would remove 4 entries" in out


def test_dry_run_report_shows_kept_and_would_remove(survey):
    code, out, _ = invoke("--root", str(survey), "--keep", "2")
    assert "kept (2):" in out
    assert "would remove (4):" in out
    assert "  f6  " in out and "  d5  " in out


def test_apply_removes_exactly_the_non_kept(survey):
    code, out, _ = invoke("--root", str(survey), "--keep", "2", "--apply",
                          "--date", "2026-11-20")
    assert code == 0
    assert top_names(survey) == {"d5", "f6", "PRUNED-20261120.md"}


def test_apply_removes_folders_and_files(survey):
    invoke("--root", str(survey), "--keep", "2", "--apply", "--date", "2026-11-20")
    assert not (survey / "d3").exists()
    assert not (survey / "f1").exists()
    assert (survey / "d5").is_dir()
    assert (survey / "f6").is_file()


def test_apply_summary_line_format(survey):
    code, out, _ = invoke("--root", str(survey), "--keep", "2", "--apply",
                          "--date", "2026-11-20")
    last = out.strip().splitlines()[-1]
    assert re.fullmatch(r"removed 4 entries, freed \d+\.\d\d MB, kept 2", last), last


def test_apply_writes_index_default_path_with_names_and_sizes(survey):
    invoke("--root", str(survey), "--keep", "2", "--apply", "--date", "2026-11-20")
    index = survey / "PRUNED-20261120.md"
    assert index.is_file()
    text = index.read_text(encoding="utf-8")
    for name in ("f1", "f2", "d3", "f4"):
        assert f"`{name}`" in text
    assert "(2026-11-20)" in text
    assert "4 entries" in text


def test_apply_index_records_cited_by(tmp_path):
    root = make_root(tmp_path)
    build(root, [("cited-old", False, BASE + 100),
                 ("plain-old", False, BASE + 200),
                 ("newest", False, BASE + 300)])
    docs = write_docs(tmp_path, {"notes.md": "cited-old", "other.md": "cited-old"})
    invoke("--root", str(root), "--keep", "1", "--apply",
           "--cited-docs", str(docs), "--date", "2026-11-20")
    text = (root / "PRUNED-20261120.md").read_text(encoding="utf-8")
    assert re.search(r"`cited-old` \(.*MB\) cited by: notes\.md, other\.md", text)
    assert re.search(r"`plain-old` \(.*MB\) cited by: not cited", text)


def test_apply_index_out_custom_path(survey, tmp_path):
    custom = tmp_path / "elsewhere" / "idx.md"
    custom.parent.mkdir()
    invoke("--root", str(survey), "--keep", "2", "--apply",
           "--index-out", str(custom), "--date", "2026-11-20")
    assert custom.is_file()
    assert "`f1`" in custom.read_text(encoding="utf-8")
    assert not (survey / "PRUNED-20261120.md").exists()


def test_index_survives_second_run_and_is_not_counted(survey):
    invoke("--root", str(survey), "--keep", "2", "--apply", "--date", "2026-11-20")
    index = survey / "PRUNED-20261120.md"
    first_text = index.read_text(encoding="utf-8")

    # New arrivals, newer than everything kept so far.
    build(survey, [("n1", False, BASE + 700), ("n2", False, BASE + 800)])
    code, out, _ = invoke("--root", str(survey), "--keep", "2", "--apply",
                          "--date", "2026-11-21")
    assert code == 0
    assert index.is_file()
    assert index.read_text(encoding="utf-8") == first_text
    assert (survey / "PRUNED-20261121.md").is_file()
    assert "kept (2):" in out
    assert "PRUNED-20261120.md" not in out


def test_same_day_second_run_appends_index_instead_of_overwriting(survey):
    invoke("--root", str(survey), "--keep", "5", "--apply", "--date", "2026-11-20")
    index = survey / "PRUNED-20261120.md"
    first = index.read_text(encoding="utf-8")
    build(survey, [("z1", False, BASE + 900), ("z2", False, BASE + 950)])
    invoke("--root", str(survey), "--keep", "5", "--apply", "--date", "2026-11-20")
    second = index.read_text(encoding="utf-8")
    assert second.startswith(first)
    assert "`f1`" in second and "`z1`" not in second


def test_apply_failure_reports_and_returns_1(survey, monkeypatch):
    real_rmtree = prune.shutil.rmtree

    def flaky(path, *a, **k):
        if os.path.basename(path) == "d3":
            raise OSError("locked")
        return real_rmtree(path, *a, **k)

    monkeypatch.setattr(prune.shutil, "rmtree", flaky)
    code, out, err = invoke("--root", str(survey), "--keep", "2", "--apply",
                            "--date", "2026-11-20")
    assert code == 1
    assert "could not remove d3" in err
    assert (survey / "d3").is_dir()
    index = (survey / "PRUNED-20261120.md").read_text(encoding="utf-8")
    assert "`d3`" not in index and "`f1`" in index


# --------------------------------------------------------------------------
# determinism


def test_date_argument_makes_index_deterministic(tmp_path):
    texts = []
    for base in ("r1", "r2"):
        root = make_root(tmp_path, base=base)
        build(root, [("f1", False, BASE + 100), ("d2", True, BASE + 200),
                     ("f3", False, BASE + 300)])
        invoke("--root", str(root), "--keep", "1", "--apply",
               "--date", "2026-11-20")
        texts.append((root / "PRUNED-20261120.md").read_bytes())
    assert texts[0] == texts[1]


def test_date_argument_accepts_both_forms():
    assert prune.parse_date("2026-11-20") == "20261120"
    assert prune.parse_date("20261120") == "20261120"


def test_invalid_date_is_refused(survey):
    code, out, err = invoke("--root", str(survey), "--keep", "2",
                            "--date", "2026-13-01")
    assert code == 2
    assert "refused" in err


# --------------------------------------------------------------------------
# refusals


@pytest.mark.parametrize("layout", [
    "other",            # tmp/other/por-survey: no data/work above it
    "work-itself",      # tmp/data/work: root must be strictly below work
    "data-not-work",    # tmp/data/notwork/por-survey
    "work-no-data",     # tmp/work/por-survey: work's parent is not data
])
def test_refuse_root_outside_data_work(tmp_path, layout):
    paths = {
        "other": tmp_path / "other" / "por-survey",
        "work-itself": tmp_path / "data" / "work",
        "data-not-work": tmp_path / "data" / "notwork" / "por-survey",
        "work-no-data": tmp_path / "work" / "por-survey",
    }
    root = paths[layout]
    root.mkdir(parents=True)
    build(root, [("a", False, BASE + 100), ("b", False, BASE + 200)])
    before = listing(root)
    code, out, err = invoke("--root", str(root), "--keep", "1", "--apply",
                            "--date", "2026-11-20")
    assert code == 2
    assert "refused" in err and "data/work" in err
    assert listing(root) == before


def test_refuse_root_with_dotdot(tmp_path, survey):
    tricky = survey / ".." / "por-survey"
    code, out, err = invoke("--root", str(tricky), "--keep", "2", "--apply",
                            "--date", "2026-11-20")
    assert code == 2
    assert ".." in err
    assert top_names(survey) == {"f1", "f2", "d3", "f4", "d5", "f6"}


@pytest.mark.parametrize("keep", ["0", "-3"])
def test_refuse_keep_below_one(survey, keep):
    before = listing(survey)
    code, out, err = invoke("--root", str(survey), "--keep", keep, "--apply",
                            "--date", "2026-11-20")
    assert code == 2
    assert "--keep must be >= 1" in err
    assert listing(survey) == before


def test_refuse_root_containing_git(tmp_path):
    root = make_root(tmp_path)
    build(root, [("a", False, BASE + 100), ("b", False, BASE + 200)])
    (root / ".git").mkdir()
    before = listing(root)
    code, out, err = invoke("--root", str(root), "--keep", "1", "--apply",
                            "--date", "2026-11-20")
    assert code == 2
    assert ".git" in err
    assert listing(root) == before


def test_refuse_nonexistent_root(tmp_path):
    code, out, err = invoke("--root", str(tmp_path / "data" / "work" / "missing"),
                            "--keep", "1")
    assert code == 2
    assert "does not exist" in err


def test_refuse_symlinked_root(tmp_path, survey):
    link = survey.parent / "link"
    symlink(str(survey), str(link), True)
    before = listing(survey)
    code, out, err = invoke("--root", str(link), "--keep", "1", "--apply",
                            "--date", "2026-11-20")
    assert code == 2
    assert "symlink or junction" in err
    assert listing(survey) == before


def test_symlink_entries_are_skipped_never_deleted(tmp_path):
    root = make_root(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    precious = outside / "precious.txt"
    precious.write_text("keep me", encoding="utf-8")
    build(root, [("old", False, BASE + 100), ("new", False, BASE + 300)])
    symlink(str(outside), str(root / "dirlink"), True)
    symlink(str(precious), str(root / "filelink"), False)

    code, out, err = invoke("--root", str(root), "--keep", "1", "--apply",
                            "--date", "2026-11-20")
    assert code == 0
    assert "skipped links (2)" in out
    assert (root / "dirlink").is_symlink()
    assert (root / "filelink").is_symlink()
    assert precious.read_text(encoding="utf-8") == "keep me"
    assert not (root / "old").exists()
    index = (root / "PRUNED-20261120.md").read_text(encoding="utf-8")
    assert "dirlink" not in index and "filelink" not in index


# --------------------------------------------------------------------------
# real tree, dry-run only


@pytest.mark.skipif(not REAL_ROOT.is_dir(),
                    reason="data/work/por-survey not present (data/ is git-ignored)")
def test_real_tree_dry_run_removes_nothing():
    before = listing(REAL_ROOT)
    result = subprocess.run(
        [sys.executable, str(REAL_TOOL), "--root", str(REAL_ROOT),
         "--keep", "10", "--cited-docs", str(REPO / "docs")],
        capture_output=True, text=True, cwd=str(REPO))
    assert result.returncode == 0, result.stderr
    assert "dry-run: would remove" in result.stdout
    assert listing(REAL_ROOT) == before
