#!/usr/bin/env python3
"""OpenUA-local DOSBox-X Win32 menu and window driver for the Pool of Radiance harness (Windows).

Status: UI DRIVER, UNTESTED LIVE. playable: false. The synthetic tests in
tests/test_por_dosbox_ui.py replace the whole Win32 layer with a fake; nothing here was run
against a real DOSBox-X window by the tests.

Every subcommand takes --pid N, the PID of OUR dosbox-x.exe. The PID is identity-checked first
(exact image name and full path, via por_dosbox_run.exe_identity_check). A PID that is not our
dosbox-x.exe is refused; another DOSBox-X (for example the user's own window) is never touched.

Subcommands
  menu                        Print the DOSBox-X main menu tree as JSON: path, text, id, popup.
  command QUERY [--dry-run] [--allow-dangerous]
                              Post WM_COMMAND for the ONE menu item matching QUERY. A query is
                              labels separated by '/', matched case-insensitively against the
                              END of an item's path ("Capture/Load state" or just "Load state").
                              The hotkey suffix after a tab is ignored. Refused on 0 or >1
                              matches, on a popup or separator, and on items whose label contains
                              quit, restart, reset, reboot or apm (unless --allow-dangerous).
  select-slot N               Post the 'Slot N [' item of the save-slot submenu.
  load-state [--slot N] [--timeout S] [--interval S]
                              Optionally select slot N, capture the window, post 'Load state',
                              then poll window captures until the image differs from the
                              pre-load capture or the timeout passes. changed=false means the
                              image did NOT change; it is never reported as a success.
  window-shot OUT.png         PrintWindow the main window (no focus needed) to an RGBA PNG.
  key KEY [KEY ...] [--hold-ms 120] [--pace-ms 200] [--allow-host-hotkeys]
                              Send guest keys to the main window by PostMessage (no focus).
                              KEY is a-z, 0-9, enter, esc, space, backspace, tab, up, down,
                              left, right, f1-f12, or a combo such as shift+x (modifiers
                              shift, ctrl, alt are pressed first and released after the key).
                              Refused: ctrl+f9 (Quit), alt+f4, and any f11 (DOSBox-X host key)
                              unless --allow-host-hotkeys. Prints JSON listing the keys sent.

Why this works without focus (verified by hand 2026-11-19): PostMessage(WM_COMMAND) to the main
window loads a slot; PrintWindow(PW_RENDERFULLCONTENT) captures the window while unfocused.
Keys work the same way (verified live 2026-11-19: PostMessage WM_KEYDOWN / WM_KEYUP to the
visible window reached the guest; see docs/por-runtime-harness.md, V8).
Menu item ids are looked up by text at run time and are never hard-coded.

Known limit: changed=true means the image differs from the pre-load capture. An animated screen
(for example the credits) can also change without a load, so look at the PNG before claiming
the state loaded. The orchestrator's M1 gate does that check.

Exit codes: 0 success; 1 error (Win32 failure, no window, PostMessage failed); 2 refused (identity,
no or ambiguous menu match, dangerous item, bad slot, bad or host-hotkey key); 3 load-state finished
but the image did not change.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

import por_dosbox_run as run
import por_gamelink as gl

TOOL_VERSION = "por_dosbox_ui/2"
WM_COMMAND = 0x0111
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
MAPVK_VK_TO_VSC = 0
MF_BYPOSITION = 0x0400
PW_RENDERFULLCONTENT = 0x00000002
DEFAULT_HOLD_MS = 120.0
DEFAULT_PACE_MS = 200.0
MENU_MAX_DEPTH = 8
SLOT_MIN, SLOT_MAX = 1, 10
DEFAULT_TIMEOUT = 20.0
DEFAULT_INTERVAL = 0.5
LOAD_LABEL = "Load state"
DANGEROUS_PATTERN = re.compile(r"\b(quit|restart|reset|reboot|apm)\b", re.IGNORECASE)


class UiError(RuntimeError):
    """A Win32 or environment failure."""


class UiRefused(UiError):
    """A guard refused the operation (identity, no or ambiguous match, dangerous item)."""


# ---------------------------------------------------------------------------
# Pure helpers (no OS access; covered by the synthetic unit tests)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class MenuEntry:
    path: Tuple[str, ...]  # labels from the menu bar down to this item (hotkey removed)
    text: str              # raw menu text with '&' removed; may carry a tab-separated hotkey
    item_id: int           # WM_COMMAND id; -1 for a popup, 0 for a separator
    popup: bool

    @property
    def path_text(self) -> str:
        return "/".join(self.path)


def normalize_label(text: str) -> str:
    """Drop the tab-separated hotkey suffix and '&' mnemonics; collapse whitespace."""
    base = text.split("\t", 1)[0].replace("&", "")
    return " ".join(base.split())


def clean_text(text: str) -> str:
    return text.replace("&", "")


def build_menu(win32, hmenu: int, prefix: Tuple[str, ...] = (), depth: int = 0) -> List[MenuEntry]:
    """Walk a menu (depth first) through the Win32 layer into flat entries with paths."""
    if depth > MENU_MAX_DEPTH:
        raise UiError(f"menu nests deeper than {MENU_MAX_DEPTH} levels")
    entries: List[MenuEntry] = []
    for pos in range(win32.menu_item_count(hmenu)):
        raw = win32.menu_string(hmenu, pos)
        label = normalize_label(raw)
        path = prefix + (label,)
        sub = win32.sub_menu(hmenu, pos)
        if sub:
            entries.append(MenuEntry(path, clean_text(raw), -1, True))
            entries.extend(build_menu(win32, sub, path, depth + 1))
        else:
            entries.append(MenuEntry(path, clean_text(raw), int(win32.menu_item_id(hmenu, pos)), False))
    return entries


def split_query(query: str) -> List[str]:
    segments = [normalize_label(part).casefold() for part in query.split("/")]
    if any(not segment for segment in segments):
        raise UiRefused(f"empty segment in menu query {query!r}")
    return segments


def find_matches(entries: Sequence[MenuEntry], query: str) -> List[MenuEntry]:
    """Entries whose last len(segments) labels equal the query segments, case-insensitively."""
    segments = split_query(query)
    n = len(segments)
    hits = []
    for entry in entries:
        if len(entry.path) < n:
            continue
        tail = [label.casefold() for label in entry.path[-n:]]
        if tail == segments:
            hits.append(entry)
    return hits


def resolve_command(entries: Sequence[MenuEntry], query: str) -> MenuEntry:
    hits = find_matches(entries, query)
    if not hits:
        raise UiRefused(f"no menu item matches {query!r}")
    if len(hits) > 1:
        listing = "; ".join(f"{h.path_text} (id {h.item_id})" for h in hits)
        raise UiRefused(f"{len(hits)} menu items match {query!r}: {listing}")
    entry = hits[0]
    if entry.popup or entry.item_id <= 0:
        raise UiRefused(f"{entry.path_text!r} is a popup or separator, not a command")
    return entry


def slot_entry(entries: Sequence[MenuEntry], slot: int) -> MenuEntry:
    if not isinstance(slot, int) or not SLOT_MIN <= slot <= SLOT_MAX:
        raise UiRefused(f"slot must be {SLOT_MIN}..{SLOT_MAX}, not {slot!r}")
    prefix = f"slot {slot} [".casefold()
    hits = [e for e in entries
            if not e.popup and e.item_id > 0 and e.path[-1].casefold().startswith(prefix)]
    if len(hits) != 1:
        raise UiRefused(f"{len(hits)} menu items start with 'Slot {slot} [' (need exactly 1)")
    return hits[0]


def dangerous_reason(entry: MenuEntry) -> Optional[str]:
    for label in entry.path:
        match = DANGEROUS_PATTERN.search(label)
        if match:
            return match.group(1).lower()
    return None


# ---- keys (PostMessage WM_KEYDOWN / WM_KEYUP; no focus needed)

VK_MODIFIERS = {"shift": 0x10, "ctrl": 0x11, "alt": 0x12}
VK_NAMED = {"enter": 0x0D, "esc": 0x1B, "space": 0x20, "backspace": 0x08, "tab": 0x09,
            "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27}
# Arrow keys are extended keys: Win32 sets bit 24 of the key message's lParam for them.
EXTENDED_VKS = frozenset({0x25, 0x26, 0x27, 0x28})
F_KEY_PATTERN = re.compile(r"^f([1-9]|1[0-2])$")
KEY_EXTENDED_BIT = 1 << 24
KEY_REPEAT_BIT = 1 << 30   # previous key state: down before this message
KEY_RELEASE_BIT = 1 << 31  # transition state: released


@dataclass(frozen=True)
class KeySpec:
    text: str                  # normalised, e.g. "shift+x"
    modifiers: Tuple[str, ...]  # modifier names, in the order typed
    key: str                   # the final key name, e.g. "x" or "f11"
    vk: int                    # virtual-key code of the final key


@dataclass(frozen=True)
class KeyEvent:
    message: int               # WM_KEYDOWN or WM_KEYUP
    vk: int
    lparam: int


def key_vk(name: str) -> int:
    if name in VK_MODIFIERS:
        return VK_MODIFIERS[name]
    if name in VK_NAMED:
        return VK_NAMED[name]
    if len(name) == 1 and "a" <= name <= "z":
        return ord(name.upper())
    if len(name) == 1 and "0" <= name <= "9":
        return ord(name)
    match = F_KEY_PATTERN.match(name)
    if match:
        return 0x70 + int(match.group(1)) - 1  # VK_F1 = 0x70
    raise UiRefused(f"unknown key name {name!r} (a-z, 0-9, enter, esc, space, backspace, tab, "
                    "up/down/left/right, f1-f12, shift/ctrl/alt)")


def parse_key_spec(text: str) -> KeySpec:
    """Parse 'x', 'f11', 'shift+x', 'ctrl+f9'. The last '+' part is the key; the rest are modifiers."""
    raw = text.strip().lower()
    parts = raw.split("+") if raw else [""]
    if any(not part for part in parts):
        raise UiRefused(f"malformed key {text!r}")
    *mods, name = parts
    seen: List[str] = []
    for mod in mods:
        if mod not in VK_MODIFIERS:
            raise UiRefused(f"unknown modifier {mod!r} in {text!r} (use shift, ctrl or alt)")
        if mod in seen:
            raise UiRefused(f"modifier {mod!r} repeated in {text!r}")
        seen.append(mod)
    vk = key_vk(name)
    return KeySpec(text="+".join(seen + [name]), modifiers=tuple(seen), key=name, vk=vk)


# Host-hotkey chords the guest must never receive from this tool: Ctrl+F9 quits DOSBox-X (V1 in
# docs/por-runtime-harness.md), Alt+F4 closes the window, and F11 is the DOSBox-X host key.
HOST_HOTKEY_RULES = (
    (frozenset({"ctrl"}), "f9", "ctrl+f9 is Quit from DOSBox-X"),
    (frozenset({"alt"}), "f4", "alt+f4 closes the window"),
    (frozenset(), "f11", "f11 is the DOSBox-X host key"),
)


def host_hotkey_reason(spec: KeySpec) -> Optional[str]:
    """A rule matches when all its modifiers are present and the key is the same (extra modifiers
    do not make a chord safe)."""
    mods = set(spec.modifiers)
    for needed, key, reason in HOST_HOTKEY_RULES:
        if spec.key == key and needed <= mods:
            return reason
    return None


def key_down_lparam(scancode: int, extended: bool) -> int:
    return 1 | (scancode << 16) | (KEY_EXTENDED_BIT if extended else 0)


def key_up_lparam(scancode: int, extended: bool) -> int:
    return key_down_lparam(scancode, extended) | KEY_REPEAT_BIT | KEY_RELEASE_BIT


def chord_events(spec: KeySpec, scancode_of: Callable[[int], int]) -> Tuple[List[KeyEvent], List[KeyEvent]]:
    """(press, release). Press: modifiers down in order, then the key down. Release: the key up,
    then the modifiers up in reverse order."""
    def event(message: int, vk: int) -> KeyEvent:
        scancode = scancode_of(vk)
        if not scancode:
            raise UiError(f"MapVirtualKey gave no scancode for virtual key 0x{vk:02X}")
        extended = vk in EXTENDED_VKS
        lparam = key_down_lparam(scancode, extended) if message == WM_KEYDOWN \
            else key_up_lparam(scancode, extended)
        return KeyEvent(message, vk, lparam)

    mod_vks = [VK_MODIFIERS[m] for m in spec.modifiers]
    press = [event(WM_KEYDOWN, vk) for vk in mod_vks] + [event(WM_KEYDOWN, spec.vk)]
    release = [event(WM_KEYUP, spec.vk)] + [event(WM_KEYUP, vk) for vk in reversed(mod_vks)]
    return press, release


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def frames_differ(before_sha: str, after_sha: str) -> bool:
    return before_sha != after_sha


def check_identity(pid: int, paths: run.Paths, lister: Callable[[], List[run.Process]]) -> run.Process:
    """The PID must be running and must be our dosbox-x.exe (exact name and full path)."""
    match = [p for p in lister() if p.pid == pid]
    if not match:
        raise UiRefused(f"PID {pid} is not running")
    check = run.exe_identity_check(match[0], paths)
    if not check.ok:
        raise UiRefused(f"refused PID {pid}: {check.detail}")
    return match[0]


def find_main_window(win32, pid: int) -> int:
    """The one top-level window of this PID that has a menu bar."""
    with_menu = [h for h in win32.windows_for_pid(pid) if win32.get_menu(h)]
    if not with_menu:
        raise UiError(f"PID {pid} has no top-level window with a menu bar yet")
    if len(with_menu) > 1:
        raise UiRefused(f"PID {pid} has {len(with_menu)} windows with a menu bar; refusing to guess")
    return with_menu[0]


# ---------------------------------------------------------------------------
# Win32 layer (ctypes only, loaded lazily; tests replace the whole class)
# ---------------------------------------------------------------------------

class _Rect(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class _BitmapInfoHeader(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
        ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16),
        ("biCompression", ctypes.c_uint32), ("biSizeImage", ctypes.c_uint32),
        ("biXPelsPerMeter", ctypes.c_int32), ("biYPelsPerMeter", ctypes.c_int32),
        ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32),
    ]


class Win32:
    """Thin layer over user32/gdi32. Nothing is loaded at import or construction time."""

    def __init__(self) -> None:
        self._user = None
        self._gdi = None

    def _libs(self):
        if self._user is None:
            run_windows_only()
            user = ctypes.WinDLL("user32", use_last_error=True)
            gdi = ctypes.WinDLL("gdi32", use_last_error=True)
            vp = ctypes.c_void_p
            user.GetWindowThreadProcessId.argtypes = [vp, ctypes.POINTER(ctypes.c_uint32)]
            user.GetWindowThreadProcessId.restype = ctypes.c_uint32
            user.EnumWindows.restype = ctypes.c_int
            user.GetMenu.argtypes = [vp]
            user.GetMenu.restype = vp
            user.GetSubMenu.argtypes = [vp, ctypes.c_int]
            user.GetSubMenu.restype = vp
            user.GetMenuItemCount.argtypes = [vp]
            user.GetMenuItemCount.restype = ctypes.c_int
            user.GetMenuStringW.argtypes = [vp, ctypes.c_uint, ctypes.c_wchar_p, ctypes.c_int, ctypes.c_uint]
            user.GetMenuStringW.restype = ctypes.c_int
            user.GetMenuItemID.argtypes = [vp, ctypes.c_int]
            user.GetMenuItemID.restype = ctypes.c_int
            user.PostMessageW.argtypes = [vp, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
            user.PostMessageW.restype = ctypes.c_int
            user.MapVirtualKeyW.argtypes = [ctypes.c_uint, ctypes.c_uint]
            user.MapVirtualKeyW.restype = ctypes.c_uint
            user.GetWindowRect.argtypes = [vp, ctypes.POINTER(_Rect)]
            user.GetWindowRect.restype = ctypes.c_int
            user.PrintWindow.argtypes = [vp, vp, ctypes.c_uint]
            user.PrintWindow.restype = ctypes.c_int
            gdi.CreateCompatibleDC.argtypes = [vp]
            gdi.CreateCompatibleDC.restype = vp
            gdi.CreateDIBSection.argtypes = [vp, ctypes.POINTER(_BitmapInfoHeader), ctypes.c_uint,
                                             ctypes.POINTER(vp), vp, ctypes.c_uint32]
            gdi.CreateDIBSection.restype = vp
            gdi.SelectObject.argtypes = [vp, vp]
            gdi.SelectObject.restype = vp
            gdi.DeleteObject.argtypes = [vp]
            gdi.DeleteObject.restype = ctypes.c_int
            gdi.DeleteDC.argtypes = [vp]
            gdi.DeleteDC.restype = ctypes.c_int
            self._user, self._gdi = user, gdi
        return self._user, self._gdi

    def windows_for_pid(self, pid: int) -> List[int]:
        user, _ = self._libs()
        found: List[int] = []
        proc_type = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_ssize_t)

        def visit(hwnd, _lparam):
            owner = ctypes.c_uint32(0)
            user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value == pid and hwnd:
                found.append(int(hwnd))
            return 1

        callback = proc_type(visit)
        user.EnumWindows(callback, 0)
        return found

    def get_menu(self, hwnd: int) -> int:
        user, _ = self._libs()
        return int(user.GetMenu(hwnd) or 0)

    def menu_item_count(self, hmenu: int) -> int:
        user, _ = self._libs()
        count = user.GetMenuItemCount(hmenu)
        if count < 0:
            raise UiError(f"GetMenuItemCount failed (Win32 error {ctypes.get_last_error()})")
        return count

    def sub_menu(self, hmenu: int, pos: int) -> int:
        user, _ = self._libs()
        return int(user.GetSubMenu(hmenu, pos) or 0)

    def menu_string(self, hmenu: int, pos: int) -> str:
        user, _ = self._libs()
        buf = ctypes.create_unicode_buffer(512)
        n = user.GetMenuStringW(hmenu, pos, buf, 512, MF_BYPOSITION)
        return buf.value[:n] if n > 0 else ""

    def menu_item_id(self, hmenu: int, pos: int) -> int:
        user, _ = self._libs()
        return int(user.GetMenuItemID(hmenu, pos))

    def post_command(self, hwnd: int, item_id: int) -> bool:
        user, _ = self._libs()
        return bool(user.PostMessageW(hwnd, WM_COMMAND, item_id, 0))

    def post_key_down(self, hwnd: int, vk: int, lparam: int) -> bool:
        user, _ = self._libs()
        return bool(user.PostMessageW(hwnd, WM_KEYDOWN, vk, lparam))

    def post_key_up(self, hwnd: int, vk: int, lparam: int) -> bool:
        user, _ = self._libs()
        return bool(user.PostMessageW(hwnd, WM_KEYUP, vk, lparam))

    def map_virtual_key(self, vk: int) -> int:
        """MapVirtualKey(vk, MAPVK_VK_TO_VSC): the scancode for a virtual key (0 if none)."""
        user, _ = self._libs()
        return int(user.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC))

    def capture(self, hwnd: int) -> Tuple[int, int, bytes]:
        """PrintWindow into a 32-bpp top-down DIB. Returns (width, height, BGRA bytes)."""
        user, gdi = self._libs()
        rect = _Rect()
        if not user.GetWindowRect(hwnd, ctypes.byref(rect)):
            raise UiError(f"GetWindowRect failed (Win32 error {ctypes.get_last_error()})")
        width, height = rect.right - rect.left, rect.bottom - rect.top
        if width <= 0 or height <= 0:
            raise UiError(f"window has no size ({width}x{height}); is it minimised?")
        header = _BitmapInfoHeader(biSize=ctypes.sizeof(_BitmapInfoHeader), biWidth=width,
                                   biHeight=-height, biPlanes=1, biBitCount=32, biCompression=0)
        bits = ctypes.c_void_p()
        mem = gdi.CreateCompatibleDC(None)
        if not mem:
            raise UiError("CreateCompatibleDC failed")
        bitmap = None
        try:
            bitmap = gdi.CreateDIBSection(mem, ctypes.byref(header), 0, ctypes.byref(bits), None, 0)
            if not bitmap or not bits.value:
                raise UiError(f"CreateDIBSection failed (Win32 error {ctypes.get_last_error()})")
            previous = gdi.SelectObject(mem, bitmap)
            ok = user.PrintWindow(hwnd, mem, PW_RENDERFULLCONTENT)
            pixels = ctypes.string_at(bits.value, width * height * 4)
            gdi.SelectObject(mem, previous)
            if not ok:
                raise UiError("PrintWindow returned 0 for the DOSBox-X window")
        finally:
            if bitmap:
                gdi.DeleteObject(bitmap)
            gdi.DeleteDC(mem)
        return width, height, pixels


def run_windows_only() -> None:
    if sys.platform != "win32":
        raise UiError("por_dosbox_ui needs Windows (user32/gdi32)")


# ---------------------------------------------------------------------------
# Session: one PID, its identity, its menu and window
# ---------------------------------------------------------------------------

@dataclass
class Session:
    pid: int
    win32: Win32 = field(default_factory=Win32)
    paths: run.Paths = field(default_factory=run.Paths)
    lister: Callable[[], List[run.Process]] = run.list_processes_windows
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic

    def window(self) -> int:
        check_identity(self.pid, self.paths, self.lister)
        return find_main_window(self.win32, self.pid)

    def menu(self) -> Tuple[int, List[MenuEntry]]:
        hwnd = self.window()
        hmenu = self.win32.get_menu(hwnd)
        return hwnd, build_menu(self.win32, hmenu)

    def post(self, hwnd: int, entry: MenuEntry, allow_dangerous: bool = False) -> None:
        reason = dangerous_reason(entry)
        if reason and not allow_dangerous:
            raise UiRefused(f"{entry.path_text!r} contains {reason!r}; refusing "
                            "(pass --allow-dangerous to post it)")
        if not self.win32.post_command(hwnd, entry.item_id):
            raise UiError(f"PostMessage(WM_COMMAND {entry.item_id}) failed")


def menu_json(entries: Sequence[MenuEntry]) -> List[dict]:
    return [{"path": e.path_text, "text": e.text, "id": e.item_id, "popup": e.popup}
            for e in entries]


def command(session: Session, query: str, allow_dangerous: bool = False,
            dry_run: bool = False) -> dict:
    hwnd, entries = session.menu()
    entry = resolve_command(entries, query)
    reason = dangerous_reason(entry)
    if reason and not allow_dangerous:
        raise UiRefused(f"{entry.path_text!r} contains {reason!r}; refusing "
                        "(pass --allow-dangerous to post it)")
    if dry_run:
        return {"dry_run": True, "path": entry.path_text, "id": entry.item_id, "posted": False}
    session.post(hwnd, entry, allow_dangerous)
    return {"posted": True, "path": entry.path_text, "id": entry.item_id}


def select_slot(session: Session, slot: int) -> dict:
    hwnd, entries = session.menu()
    entry = slot_entry(entries, slot)
    session.post(hwnd, entry)
    return {"posted": True, "slot": slot, "path": entry.path_text, "id": entry.item_id}


@dataclass
class LoadResult:
    changed: bool
    slot: Optional[int]
    command_path: str
    before_sha256: str
    after_sha256: str
    polls: int
    elapsed_seconds: float
    width: int
    height: int
    frame: bytes  # the last BGRA capture (the changed frame when changed is true)

    def as_json(self) -> dict:
        return {"changed": self.changed, "slot": self.slot, "command": self.command_path,
                "before_sha256": self.before_sha256, "after_sha256": self.after_sha256,
                "polls": self.polls, "elapsed_seconds": round(self.elapsed_seconds, 3),
                "width": self.width, "height": self.height, "tool": TOOL_VERSION}


def load_state(session: Session, slot: Optional[int] = None, timeout: float = DEFAULT_TIMEOUT,
               interval: float = DEFAULT_INTERVAL) -> LoadResult:
    if timeout <= 0 or interval <= 0:
        raise UiRefused("timeout and interval must be positive")
    hwnd, entries = session.menu()
    if slot is not None:
        select = slot_entry(entries, slot)
        session.post(hwnd, select)
        session.sleep(interval)
    load = resolve_command(entries, LOAD_LABEL)
    if dangerous_reason(load):  # cannot happen for the fixed label; kept as a guard
        raise UiRefused(f"{load.path_text!r} is a dangerous item")
    width, height, before = session.win32.capture(hwnd)
    before_sha = sha256_hex(before)
    session.post(hwnd, load)
    started = session.clock()
    deadline = started + timeout
    polls = 0
    after_sha = before_sha
    frame = before
    changed = False
    while True:
        session.sleep(interval)
        polls += 1
        width, height, frame = session.win32.capture(hwnd)
        after_sha = sha256_hex(frame)
        if frames_differ(before_sha, after_sha):
            changed = True
            break
        if session.clock() >= deadline:
            break
    return LoadResult(changed=changed, slot=slot, command_path=load.path_text,
                      before_sha256=before_sha, after_sha256=after_sha, polls=polls,
                      elapsed_seconds=session.clock() - started, width=width, height=height,
                      frame=frame)


def window_shot(session: Session, output: Path) -> dict:
    hwnd = session.window()
    width, height, pixels = session.win32.capture(hwnd)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(gl.png_bytes(width, height, pixels))
    return {"output": str(output), "width": width, "height": height,
            "sha256_bgra": sha256_hex(pixels), "focus": "not required (PrintWindow)"}


def _post_key_event(session: Session, hwnd: int, event: KeyEvent) -> None:
    if event.message == WM_KEYDOWN:
        ok = session.win32.post_key_down(hwnd, event.vk, event.lparam)
    else:
        ok = session.win32.post_key_up(hwnd, event.vk, event.lparam)
    if not ok:
        name = "WM_KEYDOWN" if event.message == WM_KEYDOWN else "WM_KEYUP"
        raise UiError(f"PostMessage({name}, VK 0x{event.vk:02X}) failed")


def send_keys(session: Session, texts: Sequence[str], hold_ms: float = DEFAULT_HOLD_MS,
              pace_ms: float = DEFAULT_PACE_MS, allow_host_hotkeys: bool = False) -> dict:
    """Post each key (or chord) to the main window: key down, hold, key up, then pace before the
    next. Parsing and the host-hotkey guard run before the PID is touched, and nothing is posted
    if any key is refused. If a post fails midway, the keys still held down are released."""
    if hold_ms < 0 or pace_ms < 0:
        raise UiRefused("hold-ms and pace-ms must be zero or more")
    if not texts:
        raise UiRefused("no keys given")
    specs = [parse_key_spec(text) for text in texts]
    if not allow_host_hotkeys:
        for spec in specs:
            reason = host_hotkey_reason(spec)
            if reason:
                raise UiRefused(f"{spec.text!r} refused: {reason} "
                                "(pass --allow-host-hotkeys to send it anyway)")
    hwnd = session.window()
    sent: List[dict] = []
    posted = 0
    for index, spec in enumerate(specs):
        press, release = chord_events(spec, session.win32.map_virtual_key)
        still_down: List[KeyEvent] = []
        try:
            for event in press:
                _post_key_event(session, hwnd, event)
                still_down.append(event)
                posted += 1
            session.sleep(hold_ms / 1000.0)
            for event in release:
                _post_key_event(session, hwnd, event)
                still_down.pop()
                posted += 1
        except Exception:
            for held in reversed(still_down):  # best effort: never leave a key held down
                try:
                    session.win32.post_key_up(hwnd, held.vk, held.lparam | KEY_REPEAT_BIT | KEY_RELEASE_BIT)
                except Exception:
                    pass
            raise
        sent.append({"spec": spec.text, "modifiers": list(spec.modifiers),
                     "vk": f"0x{spec.vk:02X}", "scancode": f"0x{(press[-1].lparam >> 16) & 0xFF:02X}"})
        if index < len(specs) - 1:
            session.sleep(pace_ms / 1000.0)
    return {"pid": session.pid, "hwnd": f"0x{hwnd:X}", "keys": sent, "hold_ms": hold_ms,
            "pace_ms": pace_ms, "messages_posted": posted,
            "focus": "not required (PostMessage)", "tool": TOOL_VERSION}


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pid", type=int, required=True,
                        help="PID of our dosbox-x.exe (identity is checked before anything else)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("menu", help="print the main menu tree as JSON")
    cmd = sub.add_parser("command", help="post WM_COMMAND for one menu item")
    cmd.add_argument("query", help='e.g. "Capture/Load state" or "Load state"')
    cmd.add_argument("--dry-run", action="store_true", help="resolve the item; post nothing")
    cmd.add_argument("--allow-dangerous", action="store_true",
                     help="allow quit/restart/reset/reboot/apm items")
    slot = sub.add_parser("select-slot", help="select save slot N from the Capture submenu")
    slot.add_argument("slot", type=int)
    load = sub.add_parser("load-state", help="optionally select a slot, load it, poll for a change")
    load.add_argument("--slot", type=int, default=None)
    load.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    load.add_argument("--interval", type=float, default=DEFAULT_INTERVAL)
    shot = sub.add_parser("window-shot", help="PrintWindow the main window to a PNG")
    shot.add_argument("output", type=Path)
    keys = sub.add_parser("key", help="post guest keys to the window (PostMessage; no focus)")
    keys.add_argument("keys", nargs="+", metavar="KEY", help="e.g. left, a, f3, shift+x")
    keys.add_argument("--hold-ms", type=float, default=DEFAULT_HOLD_MS,
                      help=f"milliseconds between key down and key up (default {DEFAULT_HOLD_MS:g})")
    keys.add_argument("--pace-ms", type=float, default=DEFAULT_PACE_MS,
                      help=f"milliseconds between keys (default {DEFAULT_PACE_MS:g})")
    keys.add_argument("--allow-host-hotkeys", action="store_true",
                      help="allow ctrl+f9, alt+f4 and f11 (DOSBox-X host keys; off by default)")
    return parser


def run_command(session: Session, args: argparse.Namespace) -> Tuple[dict, int]:
    if args.command == "menu":
        _, entries = session.menu()
        return {"pid": session.pid, "items": menu_json(entries)}, 0
    if args.command == "command":
        return command(session, args.query, args.allow_dangerous, args.dry_run), 0
    if args.command == "select-slot":
        return select_slot(session, args.slot), 0
    if args.command == "load-state":
        result = load_state(session, args.slot, args.timeout, args.interval)
        return result.as_json(), (0 if result.changed else 3)
    if args.command == "window-shot":
        return window_shot(session, args.output), 0
    if args.command == "key":
        return send_keys(session, args.keys, args.hold_ms, args.pace_ms,
                         args.allow_host_hotkeys), 0
    raise UiError(f"unknown command {args.command}")


def main(argv: Optional[Sequence[str]] = None, *, win32: Optional[Win32] = None,
         paths: Optional[run.Paths] = None,
         lister: Optional[Callable[[], List[run.Process]]] = None,
         sleep: Optional[Callable[[float], None]] = None,
         clock: Optional[Callable[[], float]] = None) -> int:
    args = build_parser().parse_args(argv)
    overrides = {k: v for k, v in {"win32": win32, "paths": paths, "lister": lister,
                                   "sleep": sleep, "clock": clock}.items() if v is not None}
    session = Session(pid=args.pid, **overrides)
    try:
        result, code = run_command(session, args)
    except UiRefused as exc:
        print(json.dumps({"refused": str(exc)}, indent=2), file=sys.stderr)
        return 2
    except (UiError, RuntimeError) as exc:  # RuntimeError: process listing failed
        print(json.dumps({"error": str(exc)}, indent=2), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    if code == 3:
        print("load-state: the image did not change; do not treat this as a loaded state",
              file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
