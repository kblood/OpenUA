"""A missing capture folder is a clean error, not a traceback.

DEFAULT_ROOT points under data/work, which is git-ignored scratch and was
partly pruned on 2026-11-19. Running the tool with no --root must report the
absent folder on stderr and exit non-zero, without writing a report.
"""
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import por_flag2_runtime_repeat as rr  # noqa: E402


def test_missing_default_root_is_a_clean_error(capsys):
    # main()'s --root default is bound at import time, so this exercises the
    # real DEFAULT_ROOT; it only applies while that folder is absent.
    if rr.DEFAULT_ROOT.exists():
        pytest.skip("default capture folder is present; the missing path is "
                    "not reachable without the default changing")
    assert rr.main([]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "error: capture folder not found" in captured.err
    assert "Traceback" not in captured.err


def test_missing_explicit_root_is_a_clean_error(tmp_path, capsys):
    absent = tmp_path / "gone"
    assert rr.main(["--root", str(absent)]) == 2
    captured = capsys.readouterr()
    assert "error: capture folder not found" in captured.err
    assert captured.out == ""
