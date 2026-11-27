"""Makefile regression: a missing Mac resource fork must not stop the build.

The frua.rsc rule used to list $(RFORK) as a bare prerequisite. With no
data/work/UnlimitedAdventures.rfork on disk, GNU Make stopped with
"No rule to make target ..." before the rule's skip branch could run, so a
clean checkout could not build without `make -o <rfork>`.

Every check runs in a sandbox copy of the build inputs under data/work/,
never in the real repo root. The Makefile's parse-time $(shell) block
deletes *.o and *.d and rewrites .machine whenever the build stamp differs,
even under `make -n`. No game data is read: the fork is a synthetic file,
and a fake python3 on PATH records which branch ran instead of running
rsrcpack.

Needs GNU make and a POSIX shell, so it skips on Windows-native hosts.
"""
import os
import shutil
import subprocess
import tempfile
import time

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(REPO, "data", "work")
MAKE = shutil.which("make")
RFORK = "data/work/UnlimitedAdventures.rfork"
COPY_TREES = ("Makefile", "toolchain", "src", "compat", "platform",
              "third_party", "tools")
FAKE_PYTHON = ("#!/bin/sh\n"
               "printf '%s\\n' \"$*\" >> \"$FAKE_PY_LOG\"\n"
               "exit 0\n")

pytestmark = pytest.mark.skipif(
    MAKE is None or os.name == "nt",
    reason="needs GNU make and a POSIX shell (run under WSL/Linux)")


def _ignore(_dir, names):
    skip = {".git", ".venv", "__pycache__", "data"}
    return [n for n in names if n in skip or n.endswith((".o", ".d"))]


@pytest.fixture
def sandbox():
    os.makedirs(WORK, exist_ok=True)
    root = tempfile.mkdtemp(prefix="makefile-rfork-", dir=WORK)
    try:
        for name in COPY_TREES:
            src = os.path.join(REPO, name)
            dst = os.path.join(root, name)
            if os.path.isdir(src):
                shutil.copytree(src, dst, ignore=_ignore)
            else:
                shutil.copy2(src, dst)
        fakebin = os.path.join(root, "fakebin")
        os.makedirs(fakebin)
        py = os.path.join(fakebin, "python3")
        with open(py, "w") as f:
            f.write(FAKE_PYTHON)
        os.chmod(py, 0o755)
        yield root
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _make(root, *args, silent=True):
    env = dict(os.environ)
    env["PATH"] = os.path.join(root, "fakebin") + os.pathsep + env.get("PATH", "")
    env["FAKE_PY_LOG"] = os.path.join(root, "python.log")
    cmd = [MAKE] + (["-s"] if silent else []) + list(args)
    return subprocess.run(cmd, cwd=root, env=env, capture_output=True,
                          text=True, timeout=120)


def _packer_log(root):
    path = os.path.join(root, "python.log")
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return f.read()


def _set_age(path, seconds_ago):
    t = time.time() - seconds_ago
    os.utime(path, (t, t))


def test_absent_rfork_reaches_skip_branch_and_keeps_existing_frua_rsc(sandbox):
    assert not os.path.exists(os.path.join(sandbox, RFORK))
    rsc = os.path.join(sandbox, "frua.rsc")
    with open(rsc, "wb") as f:
        f.write(b"PRIOR OUTPUT - must survive\n")
    # Make the rule out of date (rsc older than its packer prerequisite) so
    # the recipe actually runs and the skip branch is exercised.
    _set_age(rsc, 3600)
    _set_age(os.path.join(sandbox, "tools", "rsrcpack.py"), 0)

    r = _make(sandbox, "frua.rsc")

    assert r.returncode == 0, r.stderr
    assert "No rule to make target" not in r.stderr
    assert "not found; skipping" in r.stdout
    assert _packer_log(sandbox) is None, "packer must not run without a fork"
    with open(rsc, "rb") as f:
        assert f.read() == b"PRIOR OUTPUT - must survive\n"


def test_present_rfork_still_selects_resource_packer(sandbox):
    rfork = os.path.join(sandbox, RFORK)
    os.makedirs(os.path.dirname(rfork), exist_ok=True)
    with open(rfork, "wb") as f:
        f.write(b"SYNTHETIC FIXTURE - not a Mac resource fork\n")

    r = _make(sandbox, "frua.rsc")

    assert r.returncode == 0, r.stderr
    assert "skipping" not in r.stdout
    assert _packer_log(sandbox) == (
        f"tools/rsrcpack.py {RFORK} --exclude CODE -o frua.rsc\n")


def test_cpu68k_nombed_target_plans_without_rfork(sandbox):
    # Dry run of the supported 68000 NOEMBED build. No cross compiler is
    # needed; the point is that the frua.rsc dependency resolves to the skip
    # recipe instead of failing the whole graph.
    r = _make(sandbox, "-n", "CPU68K=68000", "NOEMBED=1", silent=False)

    assert r.returncode == 0, r.stderr
    assert "No rule to make target" not in r.stderr
    assert "UnlimitedAdventures.rfork not found; skipping" in r.stdout
