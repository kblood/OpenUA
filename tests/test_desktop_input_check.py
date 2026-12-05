"""desktop_input_check: the pure detection rule (no Win32 calls)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import desktop_input_check as dic  # noqa: E402


def w(hwnd, enabled=True, visible=True, owner=0, cloaked=False, title="t"):
	return {"hwnd": hwnd, "enabled": enabled, "visible": visible, "owner": owner, "cloaked": cloaked,
			"title": title, "proc": "opera.exe", "pid": 1, "hung": False}


def test_orphaned_disabled_is_reported():
	rows = [w(1, enabled=False), w(2), w(3, visible=False, owner=1)]   # hidden owned popup does not count
	assert [x["hwnd"] for x in dic.orphaned_disabled(rows)] == [1]


def test_disabled_with_visible_modal_is_normal():
	rows = [w(1, enabled=False), w(9, owner=1, title="Save as")]
	assert dic.orphaned_disabled(rows) == []


def test_hidden_cloaked_untitled_owned_are_ignored():
	rows = [w(1, enabled=False, visible=False), w(2, enabled=False, cloaked=True),
			w(3, enabled=False, title=""), w(4, enabled=False, owner=7)]
	assert dic.orphaned_disabled(rows) == []


def test_disabled_taskbar_is_reported_despite_no_title():
	tray = w(5, enabled=False, title="")
	tray["cls"] = "Shell_TrayWnd"
	assert [x["hwnd"] for x in dic.orphaned_disabled([tray])] == [5]
