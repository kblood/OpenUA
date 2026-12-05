#!/usr/bin/env python3
"""Find visible top-level windows that ignore the mouse because Windows marks them DISABLED.

Background (docs/dos-runs-desktop-safety.md): on 2026-12-05 one Opera window stopped taking mouse
clicks (typing still worked) while a visible DOSBox-X test window was open. The window was
visible, not hung, and DISABLED (IsWindowEnabled = 0) with no visible modal dialog owning it -
an "orphaned" disable. A disabled window keeps the keyboard focus it had but gets no mouse input.

  python tools/desktop_input_check.py            # report; exit 1 if any orphaned disabled window
  python tools/desktop_input_check.py --json F   # also write the survey to F (for before/after runs)
  python tools/desktop_input_check.py --fix HWND # re-enable ONE window the user named (hex HWND)

Read-only by default: only Enum/Get/Is* calls. --fix calls EnableWindow(hwnd, TRUE) on exactly the
HWND given, and only when it is visible, disabled and owns no visible enabled window. It never
shows, moves, focuses or sends input to anything.
"""
import argparse
import json
import sys
from typing import Dict, List


def orphaned_disabled(windows: List[Dict]) -> List[Dict]:
    """Visible, disabled top-level windows that own no visible window (no modal dialog to finish).
    `windows` rows: hwnd, visible, enabled, owner (0 = none), cloaked, proc, title."""
    owners_with_visible_child = {w["owner"] for w in windows if w["owner"] and w["visible"] and not w["cloaked"]}
    return [w for w in windows
            if w["visible"] and not w["cloaked"] and not w["enabled"] and not w["owner"]
            and w["hwnd"] not in owners_with_visible_child
            and (w["title"] or w.get("cls") in UNTITLED_SHELL_CLASSES)]


# The taskbar windows have no title, so the title filter alone would miss a frozen taskbar.
UNTITLED_SHELL_CLASSES = ("Shell_TrayWnd", "Shell_SecondaryTrayWnd")


def survey() -> List[Dict]:  # pragma: no cover - Win32 only
    import ctypes
    import ctypes.wintypes as W
    u = ctypes.windll.user32
    k = ctypes.windll.kernel32
    u.GetWindow.restype = W.HWND
    rows: List[Dict] = []

    def pname(pid):
        h = k.OpenProcess(0x1000, False, pid)
        if not h:
            return "?"
        buf = ctypes.create_unicode_buffer(260)
        n = W.DWORD(260)
        ok = k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
        k.CloseHandle(h)
        return buf.value.rsplit(chr(92), 1)[-1] if ok else "?"

    def cb(h, _):
        hw = W.HWND(h)
        pid = W.DWORD()
        u.GetWindowThreadProcessId(hw, ctypes.byref(pid))
        t = ctypes.create_unicode_buffer(200)
        u.GetWindowTextW(hw, t, 200)
        c = ctypes.create_unicode_buffer(100)
        u.GetClassNameW(hw, c, 100)
        cloaked = ctypes.c_int(0)
        try:
            ctypes.windll.dwmapi.DwmGetWindowAttribute(hw, 14, ctypes.byref(cloaked), 4)
        except OSError:
            pass
        owner = u.GetWindow(hw, 4)
        rows.append({"hwnd": h, "pid": pid.value, "proc": pname(pid.value), "title": t.value, "cls": c.value,
                     "visible": bool(u.IsWindowVisible(hw)), "enabled": bool(u.IsWindowEnabled(hw)),
                     "hung": bool(u.IsHungAppWindow(hw)), "owner": owner or 0, "cloaked": bool(cloaked.value)})
        return True

    u.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_size_t, W.LPARAM)(cb), 0)
    return rows


def fix(hwnd: int) -> str:  # pragma: no cover - Win32 only
    import ctypes
    import ctypes.wintypes as W
    rows = survey()
    target = [w for w in orphaned_disabled(rows) if w["hwnd"] == hwnd]
    if not target:
        return "refused: %x is not a visible, orphaned disabled window" % hwnd
    ctypes.windll.user32.EnableWindow(W.HWND(hwnd), True)
    ok = ctypes.windll.user32.IsWindowEnabled(W.HWND(hwnd))
    return "%s %x (%s, %s): enabled=%d" % ("re-enabled" if ok else "FAILED", hwnd,
                                             target[0]["proc"], target[0]["title"][:50], ok)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", metavar="FILE")
    ap.add_argument("--fix", metavar="HWND", help="hex HWND of ONE window to re-enable")
    a = ap.parse_args(argv)
    if a.fix:
        msg = fix(int(a.fix, 16))
        print(msg)
        return 0 if msg.startswith("re-enabled") else 2
    rows = survey()
    bad = orphaned_disabled(rows)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"windows": rows, "orphaned_disabled": bad}, f, indent=1)
    for w in bad:
        print("DISABLED (ignores mouse): %x %s pid %d  %s" % (w["hwnd"], w["proc"], w["pid"], w["title"][:60] or w.get("cls", "")))
    hung = [w for w in rows if w["visible"] and w["hung"]]
    for w in hung:
        print("HUNG: %x %s pid %d  %s" % (w["hwnd"], w["proc"], w["pid"], w["title"][:60]))
    if not bad and not hung:
        print("ok: no visible window is disabled without a dialog, none hung")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
