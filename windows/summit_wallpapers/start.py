"""The way in. Summit runs once: a start while it runs hands over to the copy that does.

A click on Summit in Start, or on its button on the taskbar, is such a start, and the gallery should be there at once.
So the running copy is looked for before Qt is loaded, which takes longer than everything else together.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import hashlib
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from .sandbox import is_packaged

SERVER = "SummitWallpapers-" + hashlib.sha1(os.environ.get("USERNAME", "").encode()).hexdigest()[:10]
PATIENCE = 10                                     # seconds: a copy that is just starting is ready long before
WAIT_OBJECT_0, WAIT_ABANDONED, ASFW_ANY = 0x0, 0x80, 0xFFFFFFFF

kernel32 = ctypes.WinDLL("kernel32")
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
kernel32.CreateMutexW.restype = wt.HANDLE
kernel32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
kernel32.WaitForSingleObject.restype = wt.DWORD
kernel32.GetCurrentProcess.restype = wt.HANDLE
kernel32.GetProcessTimes.argtypes = [wt.HANDLE] + [ctypes.POINTER(ctypes.c_uint64)] * 4
SINCE_1601 = 11_644_473_600                       # seconds from there to 1970, where Windows and Python start to count
_running = None                                   # the mutex the running copy holds until it ends


def started() -> float:
    """When Windows started this copy, on the clock time.monotonic() reads in every program alike. That is when you clicked,
    give or take a tenth of a second; on a slow PC, this line runs a second later."""
    created, *others = (ctypes.c_uint64() for _ in range(4))
    kernel32.GetProcessTimes(kernel32.GetCurrentProcess(), ctypes.byref(created), *map(ctypes.byref, others))
    return time.monotonic() - (time.time() - (created.value / 1e7 - SINCE_1601))


def tell(message: str) -> bool:
    """MESSAGE to the running copy (a wish for App.do and when it was made); False when none is there to take it."""
    ctypes.WinDLL("user32").AllowSetForegroundWindow(ASFW_ANY)     # the focus this start was given is for the gallery
    try:
        with open(rf"\\.\pipe\{SERVER}", "r+b", buffering=0) as pipe:
            pipe.write(message.encode())
        return True
    except OSError:                               # no such pipe, or all its ends are taken for a moment
        return False


def first(message: str) -> bool:
    """True for the copy that is to run; False once MESSAGE is with the one that does. Two starts at once (a double
    click) make one copy: the second waits until the first can take its message."""
    global _running
    if tell(message):
        return False
    _running = kernel32.CreateMutexW(None, False, "Local\\" + SERVER)
    end = time.monotonic() + PATIENCE
    while kernel32.WaitForSingleObject(_running, 50) not in (WAIT_OBJECT_0, WAIT_ABANDONED):
        if tell(message) or time.monotonic() > end:
            return False
    return True


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    wish = next((w for w in ("settings", "random", "next") if f"--{w}" in argv), None)     # the button's own menu
    if wish is None and is_packaged():
        # from Start or the taskbar: the gallery; from the startup task at sign-in: just the tray icon. Asked on another
        # thread: this one is to be Qt's, which sets it up for itself.
        from . import package
        with ThreadPoolExecutor(1) as other:
            argv.append("--background" if other.submit(package.started_at_sign_in).result() else "--gallery")
    if not first(f"{wish or ('nothing' if '--background' in argv else 'gallery')} {started():.3f}"):
        return 0
    from .app import main as run
    return run(argv)
