"""Tests for tools/por_dosbox_ui.py (DOSBox-X menu and window driver).

Everything here is synthetic. The Win32 layer is replaced by FakeWin32 (a menu tree, a posted
list, and a queue of frames); the process table is an injected list; sleep and clock are fakes.
An autouse fixture makes any real ctypes WinDLL/windll call, any subprocess call, and any real
process listing fail the test. No DOSBox-X window is found, messaged or captured.
"""
import ctypes
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_dosbox_run as run  # noqa: E402
import por_dosbox_ui as ui  # noqa: E402

USER_PID = 22556  # the user's own DOSBox-X window: must never be touched
OUR_PID = 4711


@pytest.fixture(autouse=True)
def no_real_os_calls(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("real OS call in a synthetic test")
    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr(ctypes, "WinDLL", refuse, raising=False)
    monkeypatch.setattr(ctypes, "windll", refuse, raising=False)


# ---------------------------------------------------------------- fakes

MENU_SPEC = [
    ("&File", [("Quit from DOSBox-X\tCtrl+F9", 4100)]),
    ("&Capture", [
        ("Save state\tF11+S", 5203),
        ("Load state\tF11+L", 5204),
        ("Select save slot", [(f"Slot {n} [Empty slot]", 4347 + n) for n in range(1, 11)]),
        ("", 0),
    ]),
    ("&Machine", [
        ("Reset virtual machine", 4096),
        ("Pause emulation\tPause", 4109),
    ]),
]


def frame(byte):
    return bytes([byte]) * 16  # a 2x2 BGRA frame


class FakeWin32:
    """Models the parts of user32/gdi32 that ui.py uses. Handles are small ints."""

    def __init__(self, spec=None, pid=OUR_PID, hwnd=0x1234, frames=None, post_ok=True,
                 extra_windows=(), menu_hwnd=True):
        self.menus = {}
        self._next = 100
        self.root = self._add(MENU_SPEC if spec is None else spec)
        self.windows = {pid: [hwnd] + list(extra_windows)}
        self.menu_of = {hwnd: self.root} if menu_hwnd else {}
        for extra in extra_windows:
            self.menu_of.setdefault(extra, 0)
        self.hwnd = hwnd
        self.posted = []
        self.post_ok = post_ok
        self.frames = list(frames) if frames is not None else [frame(1)]
        self.captures = 0

    def _add(self, spec):
        handle = self._next
        self._next += 1
        items = []
        for entry in spec:
            text, value = entry
            if isinstance(value, list):
                items.append((text, -1, self._add(value)))
            else:
                items.append((text, value, 0))
        self.menus[handle] = items
        return handle

    # the Win32 surface used by ui.py
    def windows_for_pid(self, pid):
        return list(self.windows.get(pid, []))

    def get_menu(self, hwnd):
        return self.menu_of.get(hwnd, 0)

    def menu_item_count(self, hmenu):
        return len(self.menus[hmenu])

    def menu_string(self, hmenu, pos):
        return self.menus[hmenu][pos][0]

    def sub_menu(self, hmenu, pos):
        return self.menus[hmenu][pos][2]

    def menu_item_id(self, hmenu, pos):
        return self.menus[hmenu][pos][1]

    def post_command(self, hwnd, item_id):
        self.posted.append((hwnd, item_id))
        return self.post_ok

    def capture(self, hwnd):
        index = min(self.captures, len(self.frames) - 1)
        self.captures += 1
        return 2, 2, self.frames[index]


def make_paths(tmp_path):
    return run.Paths(dbx_dir=tmp_path / "dbx", work_root=tmp_path)


def our_proc(paths, pid=OUR_PID):
    return run.Process(pid=pid, name="dosbox-x.exe", path=str(paths.exe), created_epoch=1.0)


def user_proc(paths):
    return run.Process(pid=USER_PID, name="dosbox-x.exe",
                       path=r"C:\Users\someone\dosbox-x\dosbox-x.exe", created_epoch=1.0)


def fake_clock():
    state = {"t": 0.0}

    def clock():
        state["t"] += 1.0
        return state["t"]
    return clock


def no_sleep(_seconds):
    return None


def session_for(tmp_path, win32=None, procs=None, **kwargs):
    paths = make_paths(tmp_path)
    if procs is None:
        procs = [our_proc(paths)]
    session = ui.Session(pid=OUR_PID, win32=win32 or FakeWin32(**kwargs), paths=paths,
                         lister=lambda: list(procs), sleep=no_sleep, clock=fake_clock())
    return session


def entries_from(win32):
    return ui.build_menu(win32, win32.root)


# ---------------------------------------------------------------- labels and matching

def test_normalize_label_drops_hotkey_suffix_and_mnemonics():
    assert ui.normalize_label("&Load state\tF11+L") == "Load state"
    assert ui.normalize_label("Slot 1 [Program: START]  (2026-11-19 20:21) - PoR") == \
        "Slot 1 [Program: START] (2026-11-19 20:21) - PoR"


def test_build_menu_produces_paths_ids_and_popup_flags():
    entries = entries_from(FakeWin32())
    by_path = {e.path_text: e for e in entries}
    assert by_path["Capture/Load state"].item_id == 5204
    assert by_path["Capture/Load state"].text == "Load state\tF11+L"
    assert by_path["Capture"].popup and by_path["Capture"].item_id == -1
    assert by_path["Capture/Select save slot/Slot 1 [Empty slot]"].item_id == 4348
    assert by_path["Capture/Select save slot/Slot 10 [Empty slot]"].item_id == 4357


def test_find_matches_suffix_is_case_insensitive_and_hotkey_free():
    entries = entries_from(FakeWin32())
    assert [e.item_id for e in ui.find_matches(entries, "Capture/Load state")] == [5204]
    assert [e.item_id for e in ui.find_matches(entries, "load STATE")] == [5204]
    assert [e.item_id for e in ui.find_matches(entries, "Save state")] == [5203]
    assert ui.find_matches(entries, "Load") == []  # exact label, not a substring


def test_resolve_command_refuses_zero_matches():
    with pytest.raises(ui.UiRefused, match="no menu item"):
        ui.resolve_command(entries_from(FakeWin32()), "Teleport")


def test_resolve_command_refuses_more_than_one_match_and_lists_them():
    spec = [("&A", [("Load state", 1)]), ("&B", [("Load state", 2)])]
    with pytest.raises(ui.UiRefused) as excinfo:
        ui.resolve_command(entries_from(FakeWin32(spec=spec)), "Load state")
    message = str(excinfo.value)
    assert "2 menu items" in message and "id 1" in message and "id 2" in message


def test_resolve_command_refuses_a_popup():
    entries = entries_from(FakeWin32())
    with pytest.raises(ui.UiRefused, match="popup or separator"):
        ui.resolve_command(entries, "Capture")


def test_split_query_rejects_empty_segments():
    with pytest.raises(ui.UiRefused, match="empty segment"):
        ui.split_query("Capture//Load state")


def test_slot_entry_finds_exactly_one_and_not_a_prefix_of_another():
    entries = entries_from(FakeWin32())
    assert ui.slot_entry(entries, 1).item_id == 4348
    assert ui.slot_entry(entries, 10).item_id == 4357


def test_slot_entry_refuses_bad_slot_numbers_and_missing_items():
    entries = entries_from(FakeWin32())
    for bad in (0, 11, -1, "1"):
        with pytest.raises(ui.UiRefused):
            ui.slot_entry(entries, bad)
    spec = [("&Capture", [("Select save slot", [("Slot 3 [Empty slot]", 4350)])])]
    with pytest.raises(ui.UiRefused, match="Slot 1"):
        ui.slot_entry(entries_from(FakeWin32(spec=spec)), 1)


def test_dangerous_items_are_detected_by_label():
    entries = entries_from(FakeWin32())
    dangerous = {e.path_text: ui.dangerous_reason(e) for e in entries if ui.dangerous_reason(e)}
    assert dangerous["File/Quit from DOSBox-X"] == "quit"
    assert dangerous["Machine/Reset virtual machine"] == "reset"
    assert "Capture/Load state" not in dangerous
    assert ui.dangerous_reason(ui.MenuEntry(("Machine", "APM shutdown"), "APM shutdown", 9, False)) == "apm"
    assert ui.dangerous_reason(ui.MenuEntry(("Restart DOSBox",), "Restart DOSBox", 9, False)) == "restart"
    assert ui.dangerous_reason(ui.MenuEntry(("Reboot",), "Reboot", 9, False)) == "reboot"
    assert ui.dangerous_reason(ui.MenuEntry(("Pause emulation",), "Pause emulation", 9, False)) is None


# ---------------------------------------------------------------- identity

def test_check_identity_accepts_only_our_exact_exe(tmp_path):
    paths = make_paths(tmp_path)
    lister = lambda: [our_proc(paths)]
    assert ui.check_identity(OUR_PID, paths, lister).pid == OUR_PID


def test_check_identity_refuses_pid_not_running(tmp_path):
    paths = make_paths(tmp_path)
    with pytest.raises(ui.UiRefused, match="not running"):
        ui.check_identity(OUR_PID, paths, lambda: [])


def test_check_identity_refuses_another_dosbox_pid(tmp_path):
    """The user's DOSBox-X (22556) is a different PID: asking for our PID must not find it."""
    paths = make_paths(tmp_path)
    with pytest.raises(ui.UiRefused):
        ui.check_identity(USER_PID, paths, lambda: [our_proc(paths), user_proc(paths)])


def test_check_identity_refuses_same_name_at_another_path(tmp_path):
    paths = make_paths(tmp_path)
    impostor = run.Process(pid=OUR_PID, name="dosbox-x.exe", path=r"C:\elsewhere\dosbox-x.exe",
                           created_epoch=1.0)
    with pytest.raises(ui.UiRefused, match="refused PID"):
        ui.check_identity(OUR_PID, paths, lambda: [impostor])


def test_session_refuses_before_touching_the_window(tmp_path):
    win32 = FakeWin32()
    session = session_for(tmp_path, win32=win32, procs=[user_proc(make_paths(tmp_path))])
    session.pid = OUR_PID
    with pytest.raises(ui.UiRefused):
        session.menu()
    assert win32.posted == [] and win32.captures == 0


def test_find_main_window_needs_exactly_one_window_with_a_menu():
    assert ui.find_main_window(FakeWin32(), OUR_PID) == 0x1234
    with pytest.raises(ui.UiError, match="no top-level window"):
        ui.find_main_window(FakeWin32(menu_hwnd=False), OUR_PID)
    two_menus = FakeWin32(extra_windows=(0x9999,))
    two_menus.menu_of[0x9999] = two_menus.root  # a second top-level window that also has a menu
    with pytest.raises(ui.UiRefused, match="refusing to guess"):
        ui.find_main_window(two_menus, OUR_PID)


# ---------------------------------------------------------------- menu and command

def test_menu_output_has_path_text_id_and_popup(tmp_path):
    session = session_for(tmp_path)
    _, entries = session.menu()
    items = ui.menu_json(entries)
    load = [i for i in items if i["path"] == "Capture/Load state"][0]
    assert load == {"path": "Capture/Load state", "text": "Load state\tF11+L", "id": 5204, "popup": False}


def test_command_dry_run_posts_nothing(tmp_path):
    win32 = FakeWin32()
    result = ui.command(session_for(tmp_path, win32=win32), "Load state", dry_run=True)
    assert result == {"dry_run": True, "path": "Capture/Load state", "id": 5204, "posted": False}
    assert win32.posted == []


def test_command_posts_wm_command_with_looked_up_id_once(tmp_path):
    win32 = FakeWin32()
    result = ui.command(session_for(tmp_path, win32=win32), "Capture/Load state")
    assert result["posted"] is True and result["id"] == 5204
    assert win32.posted == [(0x1234, 5204)]
    assert ui.WM_COMMAND == 0x0111


def test_command_refuses_dangerous_items_without_flag(tmp_path):
    win32 = FakeWin32()
    session = session_for(tmp_path, win32=win32)
    with pytest.raises(ui.UiRefused, match="quit"):
        ui.command(session, "Quit from DOSBox-X")
    with pytest.raises(ui.UiRefused, match="reset"):
        ui.command(session, "Reset virtual machine")
    assert win32.posted == []


def test_command_allows_dangerous_items_only_with_flag(tmp_path):
    win32 = FakeWin32()
    result = ui.command(session_for(tmp_path, win32=win32), "Reset virtual machine",
                        allow_dangerous=True)
    assert result["id"] == 4096 and win32.posted == [(0x1234, 4096)]


def test_command_post_failure_is_an_error_not_a_success(tmp_path):
    session = session_for(tmp_path, win32=FakeWin32(post_ok=False))
    with pytest.raises(ui.UiError, match="PostMessage"):
        ui.command(session, "Load state")


def test_select_slot_posts_the_slot_item(tmp_path):
    win32 = FakeWin32()
    result = ui.select_slot(session_for(tmp_path, win32=win32), 1)
    assert result["id"] == 4348 and win32.posted == [(0x1234, 4348)]


# ---------------------------------------------------------------- load-state

def test_load_state_reports_changed_after_a_differing_frame(tmp_path):
    win32 = FakeWin32(frames=[frame(1), frame(1), frame(2)])
    result = ui.load_state(session_for(tmp_path, win32=win32), slot=1, timeout=10, interval=0.5)
    assert result.changed is True
    assert result.polls == 2
    assert result.before_sha256 == ui.sha256_hex(frame(1))
    assert result.after_sha256 == ui.sha256_hex(frame(2))
    assert result.frame == frame(2)
    assert win32.posted == [(0x1234, 4348), (0x1234, 5204)]  # slot first, then Load state


def test_load_state_without_slot_posts_only_load(tmp_path):
    win32 = FakeWin32(frames=[frame(1), frame(2)])
    result = ui.load_state(session_for(tmp_path, win32=win32))
    assert result.changed and result.slot is None
    assert win32.posted == [(0x1234, 5204)]


def test_load_state_does_not_claim_success_when_the_image_is_unchanged(tmp_path):
    win32 = FakeWin32(frames=[frame(7)])
    result = ui.load_state(session_for(tmp_path, win32=win32), timeout=3, interval=1)
    assert result.changed is False
    assert result.polls >= 1
    assert result.before_sha256 == result.after_sha256
    assert win32.posted == [(0x1234, 5204)]  # it still posted once; it did not retry


def test_load_state_rejects_non_positive_timing(tmp_path):
    with pytest.raises(ui.UiRefused):
        ui.load_state(session_for(tmp_path), timeout=0)


def test_load_state_respects_timeout_bound(tmp_path):
    win32 = FakeWin32(frames=[frame(3)])
    result = ui.load_state(session_for(tmp_path, win32=win32), timeout=5, interval=0.5)
    assert result.changed is False
    assert result.polls <= 6  # the clock steps by one per call; the deadline stops the loop


def test_load_state_stops_before_posting_if_the_slot_is_missing(tmp_path):
    spec = [("&Capture", [("Load state", 5204)])]
    win32 = FakeWin32(spec=spec)
    with pytest.raises(ui.UiRefused, match="Slot 1"):
        ui.load_state(session_for(tmp_path, win32=win32), slot=1)
    assert win32.posted == []


# ---------------------------------------------------------------- window-shot and PNG

def png_size(path):
    data = Path(path).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert data[12:16] == b"IHDR"
    return struct.unpack(">II", data[16:24])


def test_window_shot_writes_a_png_of_the_window_size(tmp_path):
    session = session_for(tmp_path, win32=FakeWin32(frames=[frame(9)]))
    out = tmp_path / "shots" / "window.png"
    result = ui.window_shot(session, out)
    assert png_size(out) == (2, 2)
    assert result["width"] == 2 and result["height"] == 2
    assert "not required" in result["focus"]


def test_png_writer_is_shared_with_the_gamelink_client():
    import por_gamelink as gl
    assert ui.gl.png_bytes is gl.png_bytes


# ---------------------------------------------------------------- CLI

def run_cli(argv, tmp_path, **kwargs):
    paths = make_paths(tmp_path)
    procs = kwargs.pop("procs", [our_proc(paths)])
    code = ui.main(argv, win32=kwargs.pop("win32", FakeWin32()), paths=paths,
                   lister=lambda: list(procs), sleep=no_sleep, clock=fake_clock())
    return code


def test_cli_requires_pid(tmp_path):
    with pytest.raises(SystemExit):
        ui.build_parser().parse_args(["menu"])


def test_cli_menu_prints_json_tree(tmp_path, capsys):
    assert run_cli(["--pid", str(OUR_PID), "menu"], tmp_path) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["pid"] == OUR_PID
    assert any(i["path"] == "Capture/Load state" and i["id"] == 5204 for i in data["items"])


def test_cli_refuses_user_pid_with_exit_2_and_posts_nothing(tmp_path, capsys):
    win32 = FakeWin32()
    paths = make_paths(tmp_path)
    code = ui.main(["--pid", str(USER_PID), "command", "Load state"], win32=win32, paths=paths,
                   lister=lambda: [user_proc(paths)], sleep=no_sleep, clock=fake_clock())
    assert code == 2
    assert "refused" in capsys.readouterr().err
    assert win32.posted == []


def test_cli_command_refusal_exit_2_for_zero_matches(tmp_path, capsys):
    assert run_cli(["--pid", str(OUR_PID), "command", "Nonexistent"], tmp_path) == 2
    assert "no menu item" in capsys.readouterr().err


def test_cli_command_dangerous_refused_exit_2(tmp_path, capsys):
    win32 = FakeWin32()
    assert run_cli(["--pid", str(OUR_PID), "command", "Quit from DOSBox-X"], tmp_path, win32=win32) == 2
    assert win32.posted == []


def test_cli_load_state_changed_exit_0(tmp_path, capsys):
    win32 = FakeWin32(frames=[frame(1), frame(2)])
    code = run_cli(["--pid", str(OUR_PID), "load-state", "--slot", "1"], tmp_path, win32=win32)
    out = json.loads(capsys.readouterr().out)
    assert code == 0
    assert out["changed"] is True and out["slot"] == 1 and out["command"] == "Capture/Load state"


def test_cli_load_state_unchanged_exit_3_and_says_so(tmp_path, capsys):
    win32 = FakeWin32(frames=[frame(5)])
    code = run_cli(["--pid", str(OUR_PID), "load-state", "--timeout", "2", "--interval", "1"],
                   tmp_path, win32=win32)
    captured = capsys.readouterr()
    assert code == 3
    assert json.loads(captured.out)["changed"] is False
    assert "did not change" in captured.err


def test_cli_no_menu_bar_is_an_error_exit_1(tmp_path, capsys):
    code = run_cli(["--pid", str(OUR_PID), "menu"], tmp_path, win32=FakeWin32(menu_hwnd=False))
    assert code == 1
    assert "no top-level window" in capsys.readouterr().err


def test_cli_command_dry_run_exit_0_posts_nothing(tmp_path, capsys):
    win32 = FakeWin32()
    assert run_cli(["--pid", str(OUR_PID), "command", "--dry-run", "Load state"], tmp_path,
                   win32=win32) == 0
    assert win32.posted == []


def test_cli_window_shot(tmp_path, capsys):
    out = tmp_path / "w.png"
    code = run_cli(["--pid", str(OUR_PID), "window-shot", str(out)], tmp_path,
                   win32=FakeWin32(frames=[frame(4)]))
    assert code == 0 and png_size(out) == (2, 2)


def test_win32_layer_loads_nothing_at_construction():
    # ctypes.WinDLL is faked to fail by the autouse fixture; construction must not call it.
    ui.Win32()


def test_cli_process_listing_failure_is_exit_1_not_a_traceback(tmp_path, capsys):
    def broken_lister():
        raise RuntimeError("process listing failed: simulated")
    code = ui.main(["--pid", str(OUR_PID), "menu"], win32=FakeWin32(), paths=make_paths(tmp_path),
                   lister=broken_lister, sleep=no_sleep, clock=fake_clock())
    assert code == 1
    assert "process listing failed" in capsys.readouterr().err


# ---------------------------------------------------------------- keys (PostMessage; no focus)

# Set-1 scancodes for the keys used below (a fake MapVirtualKey table; the real call is live-only).
KEY_SCAN = {0x10: 0x2A, 0x11: 0x1D, 0x12: 0x38, 0x41: 0x1E, 0x4C: 0x26, 0x58: 0x2D, 0x78: 0x43,
            0x7A: 0x57, 0x73: 0x3E, 0x25: 0x4B, 0x26: 0x48, 0x27: 0x4D, 0x28: 0x50, 0x0D: 0x1C,
            0x70: 0x3B, 0x7B: 0x58}


class KeyWin32(FakeWin32):
    """FakeWin32 plus the three key calls. Records every key message; can fail one post."""

    def __init__(self, *args, fail_post_number=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.key_messages = []   # (message, vk, lparam)
        self.key_post_count = 0
        self.fail_post_number = fail_post_number

    def _record(self, message, vk, lparam):
        self.key_post_count += 1
        if self.key_post_count == self.fail_post_number:
            return False
        self.key_messages.append((message, vk, lparam))
        return True

    def post_key_down(self, hwnd, vk, lparam):
        return self._record(ui.WM_KEYDOWN, vk, lparam)

    def post_key_up(self, hwnd, vk, lparam):
        return self._record(ui.WM_KEYUP, vk, lparam)

    def map_virtual_key(self, vk):
        return KEY_SCAN.get(vk, 0)


class RecordingSleep:
    def __init__(self):
        self.seconds = []

    def __call__(self, seconds):
        self.seconds.append(seconds)


def key_session(tmp_path, win32=None, procs=None, sleeper=None):
    paths = make_paths(tmp_path)
    if procs is None:
        procs = [our_proc(paths)]
    return ui.Session(pid=OUR_PID, win32=win32 or KeyWin32(), paths=paths,
                      lister=lambda: list(procs), sleep=sleeper or RecordingSleep(),
                      clock=fake_clock())


# ---- parsing

@pytest.mark.parametrize("text, vk, text_out", [
    ("a", 0x41, "a"), ("L", 0x4C, "l"), ("z", 0x5A, "z"), ("0", 0x30, "0"), ("9", 0x39, "9"),
    ("enter", 0x0D, "enter"), ("esc", 0x1B, "esc"), ("space", 0x20, "space"),
    ("backspace", 0x08, "backspace"), ("tab", 0x09, "tab"),
    ("up", 0x26, "up"), ("down", 0x28, "down"), ("left", 0x25, "left"), ("right", 0x27, "right"),
    ("f1", 0x70, "f1"), ("F9", 0x78, "f9"), ("f11", 0x7A, "f11"), ("f12", 0x7B, "f12"),
    ("Shift+X", 0x58, "shift+x"), ("ctrl+a", 0x41, "ctrl+a"), ("alt+f4", 0x73, "alt+f4"),
])
def test_parse_key_spec_accepts_the_documented_names(text, vk, text_out):
    spec = ui.parse_key_spec(text)
    assert spec.vk == vk
    assert spec.text == text_out


@pytest.mark.parametrize("text", ["f0", "f13", "enter2", "meta+x", "shift+", "+x",
                                  "shift+shift+x", "f9+ctrl", "", "   ", "x y"])
def test_parse_key_spec_refuses_bad_names(text):
    with pytest.raises(ui.UiRefused):
        ui.parse_key_spec(text)


def test_modifier_only_keys_are_accepted_as_keys():
    assert ui.parse_key_spec("shift").vk == 0x10
    assert ui.parse_key_spec("ctrl").vk == 0x11
    assert ui.parse_key_spec("alt").vk == 0x12


# ---- host-hotkey guard

@pytest.mark.parametrize("text, reason_part", [
    ("ctrl+f9", "Quit from DOSBox-X"),
    ("CTRL+F9", "Quit from DOSBox-X"),
    ("shift+ctrl+f9", "Quit from DOSBox-X"),
    ("ctrl+alt+f9", "Quit from DOSBox-X"),
    ("alt+f4", "closes the window"),
    ("alt+shift+f4", "closes the window"),
    ("f11", "host key"),
    ("F11", "host key"),
    ("shift+f11", "host key"),
    ("ctrl+f11", "host key"),
])
def test_host_hotkey_chords_are_recognised(text, reason_part):
    reason = ui.host_hotkey_reason(ui.parse_key_spec(text))
    assert reason and reason_part in reason


@pytest.mark.parametrize("text", ["f9", "ctrl+f4", "alt+f9", "shift+f4", "f4", "ctrl+x", "f10", "f12"])
def test_non_host_chords_are_not_refused(text):
    assert ui.host_hotkey_reason(ui.parse_key_spec(text)) is None


def test_send_keys_refuses_host_hotkeys_and_posts_nothing(tmp_path):
    win32 = KeyWin32()
    session = key_session(tmp_path, win32=win32)
    for text in ["ctrl+f9", "alt+f4", "f11", "shift+f11"]:
        with pytest.raises(ui.UiRefused):
            ui.send_keys(session, ["left", text])
    assert win32.key_messages == [] and win32.key_post_count == 0


def test_send_keys_refusal_happens_before_the_pid_is_checked(tmp_path):
    # Parsing and the host-hotkey guard touch no OS state, so they run before the PID is checked.
    session = key_session(tmp_path, procs=[])  # PID not running
    with pytest.raises(ui.UiRefused, match="Quit from DOSBox-X"):
        ui.send_keys(session, ["ctrl+f9"])


def test_send_keys_allows_host_hotkeys_only_with_the_flag(tmp_path):
    win32 = KeyWin32()
    session = key_session(tmp_path, win32=win32)
    result = ui.send_keys(session, ["ctrl+f9"], allow_host_hotkeys=True)
    assert result["keys"][0]["spec"] == "ctrl+f9"
    assert win32.key_messages[0][0] == ui.WM_KEYDOWN


# ---- messages and timing

def test_chord_events_press_modifiers_first_and_release_after():
    spec = ui.parse_key_spec("shift+x")
    press, release = ui.chord_events(spec, lambda vk: KEY_SCAN[vk])
    assert [(e.message, e.vk) for e in press] == [(ui.WM_KEYDOWN, 0x10), (ui.WM_KEYDOWN, 0x58)]
    assert [(e.message, e.vk) for e in release] == [(ui.WM_KEYUP, 0x58), (ui.WM_KEYUP, 0x10)]


def test_key_lparams_match_the_verified_format():
    # Verified live 2026-11-19 (L and A): down = 1 | scancode<<16; up adds bits 30 and 31.
    assert ui.key_down_lparam(0x26, extended=False) == 1 | (0x26 << 16) == 0x260001
    assert ui.key_up_lparam(0x26, extended=False) == 1 | (0x26 << 16) | (1 << 30) | (1 << 31) == 0xC0260001


def test_arrow_keys_carry_the_extended_bit_documented_by_win32_not_live_verified():
    # Win32 sets bit 24 for extended keys (arrows). Not verified live; see the harness doc.
    press, _ = ui.chord_events(ui.parse_key_spec("left"), lambda vk: KEY_SCAN[vk])
    assert press[0].lparam == 1 | (0x4B << 16) | (1 << 24)
    press, _ = ui.chord_events(ui.parse_key_spec("a"), lambda vk: KEY_SCAN[vk])
    assert press[0].lparam & (1 << 24) == 0


def test_send_keys_posts_in_order_and_paces_with_the_given_timings(tmp_path):
    win32 = KeyWin32()
    sleeper = RecordingSleep()
    session = key_session(tmp_path, win32=win32, sleeper=sleeper)
    result = ui.send_keys(session, ["l", "a"], hold_ms=120, pace_ms=200)
    assert [(m, vk) for m, vk, _ in win32.key_messages] == [
        (ui.WM_KEYDOWN, 0x4C), (ui.WM_KEYUP, 0x4C), (ui.WM_KEYDOWN, 0x41), (ui.WM_KEYUP, 0x41)]
    # hold between down and up (0.12 s), pace between the two keys (0.2 s); nothing after the last
    assert sleeper.seconds == [0.12, 0.2, 0.12]
    assert result["messages_posted"] == 4
    assert result["keys"] == [{"spec": "l", "modifiers": [], "vk": "0x4C", "scancode": "0x26"},
                              {"spec": "a", "modifiers": [], "vk": "0x41", "scancode": "0x1E"}]
    assert result["focus"] == "not required (PostMessage)"


def test_defaults_are_120_ms_hold_and_200_ms_pace():
    assert ui.DEFAULT_HOLD_MS == 120 and ui.DEFAULT_PACE_MS == 200


def test_send_keys_chord_sends_modifiers_then_key_then_releases(tmp_path):
    win32 = KeyWin32()
    session = key_session(tmp_path, win32=win32)
    ui.send_keys(session, ["shift+x"])
    assert [(m, vk) for m, vk, _ in win32.key_messages] == [
        (ui.WM_KEYDOWN, 0x10), (ui.WM_KEYDOWN, 0x58), (ui.WM_KEYUP, 0x58), (ui.WM_KEYUP, 0x10)]


def test_send_keys_refuses_empty_and_negative_timing(tmp_path):
    session = key_session(tmp_path)
    with pytest.raises(ui.UiRefused, match="no keys"):
        ui.send_keys(session, [])
    with pytest.raises(ui.UiRefused, match="zero or more"):
        ui.send_keys(session, ["a"], hold_ms=-1)
    with pytest.raises(ui.UiRefused, match="zero or more"):
        ui.send_keys(session, ["a"], pace_ms=-5)


def test_send_keys_refuses_a_user_pid_and_posts_nothing(tmp_path):
    paths = make_paths(tmp_path)
    win32 = KeyWin32(pid=USER_PID)
    session = ui.Session(pid=USER_PID, win32=win32, paths=paths, lister=lambda: [user_proc(paths)],
                         sleep=no_sleep, clock=fake_clock())
    with pytest.raises(ui.UiRefused, match="refused PID"):
        ui.send_keys(session, ["a"])
    assert win32.key_messages == []


def test_send_keys_unmapped_virtual_key_is_an_error_and_posts_nothing(tmp_path):
    win32 = KeyWin32()
    win32.map_virtual_key = lambda vk: 0
    session = key_session(tmp_path, win32=win32)
    with pytest.raises(ui.UiError, match="no scancode"):
        ui.send_keys(session, ["a"])
    assert win32.key_messages == []


def test_failed_post_mid_chord_releases_the_keys_still_held(tmp_path):
    # post 1 = shift down, post 2 = x down (fails): the shift must be released, not left held.
    win32 = KeyWin32(fail_post_number=2)
    session = key_session(tmp_path, win32=win32)
    with pytest.raises(ui.UiError, match="WM_KEYDOWN, VK 0x58"):
        ui.send_keys(session, ["shift+x"])
    assert win32.key_messages == [(ui.WM_KEYDOWN, 0x10, 1 | (0x2A << 16)),
                                  (ui.WM_KEYUP, 0x10, 1 | (0x2A << 16) | (1 << 30) | (1 << 31))]


def test_win32_key_calls_post_the_documented_message_numbers(monkeypatch):
    calls = []

    class FakeUser:
        def PostMessageW(self, hwnd, message, wparam, lparam):
            calls.append(("post", hwnd, message, wparam, lparam))
            return 1

        def MapVirtualKeyW(self, vk, kind):
            calls.append(("map", vk, kind))
            return 0x1E

    monkeypatch.setattr(ui.Win32, "_libs", lambda self: (FakeUser(), None))
    w = ui.Win32()
    assert w.post_key_down(0x99, 0x41, 0x1E0001) is True
    assert w.post_key_up(0x99, 0x41, 0xC01E0001) is True
    assert w.map_virtual_key(0x41) == 0x1E
    assert calls == [("post", 0x99, 0x100, 0x41, 0x1E0001),
                     ("post", 0x99, 0x101, 0x41, 0xC01E0001),
                     ("map", 0x41, 0)]


def test_win32_post_failure_reports_false_not_success(monkeypatch):
    class FailUser:
        def PostMessageW(self, *args):
            return 0

    monkeypatch.setattr(ui.Win32, "_libs", lambda self: (FailUser(), None))
    assert ui.Win32().post_key_down(1, 0x41, 0) is False


def test_win32_key_layer_loads_nothing_at_construction():
    ui.Win32()  # ctypes.WinDLL is faked to fail by the autouse fixture


# ---- CLI

def run_key_cli(argv, tmp_path, win32=None, procs=None):
    paths = make_paths(tmp_path)
    if procs is None:
        procs = [our_proc(paths)]
    win32 = win32 or KeyWin32()
    code = ui.main(["--pid", str(OUR_PID)] + argv, win32=win32, paths=paths,
                   lister=lambda: list(procs), sleep=no_sleep, clock=fake_clock())
    return code, win32


def test_cli_key_sends_and_prints_the_keys_as_json(tmp_path, capsys):
    code, win32 = run_key_cli(["key", "l", "a", "--hold-ms", "5", "--pace-ms", "0"], tmp_path)
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert [k["spec"] for k in out["keys"]] == ["l", "a"]
    assert out["messages_posted"] == 4 and out["hold_ms"] == 5.0 and out["pace_ms"] == 0.0
    assert len(win32.key_messages) == 4


def test_cli_key_defaults_are_the_documented_timings(tmp_path, capsys):
    code, _ = run_key_cli(["key", "left"], tmp_path)
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["hold_ms"] == 120.0 and out["pace_ms"] == 200.0


def test_cli_key_host_hotkey_is_refused_with_exit_2_and_posts_nothing(tmp_path, capsys):
    code, win32 = run_key_cli(["key", "ctrl+f9"], tmp_path)
    assert code == 2
    assert "Quit from DOSBox-X" in capsys.readouterr().err
    assert win32.key_post_count == 0


def test_cli_key_allow_host_hotkeys_sends_the_chord(tmp_path, capsys):
    code, win32 = run_key_cli(["key", "f11", "--allow-host-hotkeys"], tmp_path)
    assert code == 0
    assert win32.key_post_count == 2


def test_cli_key_refuses_unknown_key_and_user_pid(tmp_path, capsys):
    code, win32 = run_key_cli(["key", "f13"], tmp_path)
    assert code == 2 and win32.key_post_count == 0
    paths = make_paths(tmp_path)
    win32 = KeyWin32(pid=USER_PID)
    code = ui.main(["--pid", str(USER_PID), "key", "a"], win32=win32, paths=paths,
                   lister=lambda: [user_proc(paths)], sleep=no_sleep, clock=fake_clock())
    assert code == 2 and win32.key_post_count == 0


def test_cli_key_post_failure_is_exit_1(tmp_path, capsys):
    code, _ = run_key_cli(["key", "a"], tmp_path, win32=KeyWin32(fail_post_number=1))
    assert code == 1
    assert "PostMessage" in capsys.readouterr().err


def test_cli_key_negative_hold_is_refused(tmp_path, capsys):
    code, win32 = run_key_cli(["key", "a", "--hold-ms", "-1"], tmp_path)
    assert code == 2 and win32.key_post_count == 0


def test_cli_key_needs_at_least_one_key(tmp_path):
    with pytest.raises(SystemExit):
        ui.build_parser().parse_args(["--pid", "1", "key"])
