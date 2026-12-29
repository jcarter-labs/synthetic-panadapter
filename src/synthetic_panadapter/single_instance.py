"""One live copy of the app at a time: two would log in to the cluster with the same callsign,
and the cluster may then refuse one of them. Windows only; elsewhere every start is allowed.

The first copy holds a named mutex, which Windows releases when the process ends, even after a
crash. Its window carries a property, so a later start can find it whatever its title is.
"""
from __future__ import annotations

import sys
import time

NAME = "jcarter-labs.synthetic-panadapter"
ALREADY_EXISTS, SW_RESTORE = 183, 9


def _dlls():
    import ctypes
    from ctypes import wintypes as w
    k, u = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("user32", use_last_error=True)
    k.CreateMutexW.argtypes, k.CreateMutexW.restype = [w.LPVOID, w.BOOL, w.LPCWSTR], w.HANDLE
    k.CloseHandle.argtypes = [w.HANDLE]
    u.SetPropW.argtypes = [w.HWND, w.LPCWSTR, w.HANDLE]
    u.GetPropW.argtypes, u.GetPropW.restype = [w.HWND, w.LPCWSTR], w.HANDLE
    for f in (u.IsIconic, u.SetForegroundWindow):
        f.argtypes = [w.HWND]
    u.ShowWindow.argtypes = [w.HWND, w.INT]
    return ctypes, w, k, u


def hold(name: str = NAME) -> int | None:
    """A handle to keep for the life of the process, or None if another copy holds it."""
    ctypes, _, k, _ = _dlls()
    ctypes.set_last_error(0)
    handle = k.CreateMutexW(None, False, f"Local\\{name}")
    if handle and ctypes.get_last_error() == ALREADY_EXISTS:
        k.CloseHandle(handle)
        return None
    return handle or 0      # 0: Windows refused the mutex; starting matters more than the check


def release(handle: int) -> None:
    _dlls()[2].CloseHandle(handle)


def mark(root, name: str = NAME) -> None:
    """Let a later start find this window."""
    if sys.platform == "win32":
        root.update_idletasks()
        _dlls()[3].SetPropW(int(root.wm_frame(), 16), name, 1)


def find(name: str = NAME) -> int | None:
    ctypes, w, _, u = _dlls()
    found = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def look(hwnd, _):
        if u.GetPropW(hwnd, name):
            found.append(hwnd)
        return not found

    u.EnumWindows(look, 0)
    return found[0] if found else None


def bring_forward(hwnd: int) -> None:
    u = _dlls()[3]
    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, SW_RESTORE)
    u.SetForegroundWindow(hwnd)


def may_start(name: str = NAME, wait: float = 8.0) -> str:
    """"start"; "shown" if the open copy was brought forward; "stuck" if a copy is running but
    shows no window. Waits meanwhile, for a copy that is just opening or closing."""
    if sys.platform != "win32":
        return "start"
    end = time.monotonic() + wait
    while True:
        if hold(name) is not None:
            return "start"
        hwnd = find(name)
        if hwnd:
            bring_forward(hwnd)
            return "shown"
        if time.monotonic() >= end:
            return "stuck"
        time.sleep(0.2)
