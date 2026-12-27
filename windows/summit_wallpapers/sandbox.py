"""What the Microsoft Store package may change in Windows, and where its own files really are.

Windows gives a packaged app a private copy of the registry and of AppData: what the app writes there is seen by the
app alone, and is deleted with it. That suits everything Summit keeps for itself. It would break one thing: the accent
colour is the user's own Windows setting, which Explorer, Settings and other apps read, so a private copy of it would
change nothing. From 24H2 on, Windows 11 lets a package write that key for real by itself (OPEN_KEYS), so Summit needs
no special permission for it. Microsoft documents this nowhere, so tools/check_package.ps1 proves it on an installed
package, on a real Windows 11, each time one is built.

platform_win refuses to write any other Windows setting from inside a package.

Run from source, nothing is private and none of this applies.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import sys

kernel32 = ctypes.windll.kernel32
kernel32.GetCurrentPackageFamilyName.argtypes = [ctypes.POINTER(wt.UINT), wt.LPWSTR]
kernel32.GetCurrentPackageFamilyName.restype = ctypes.c_long
APPMODEL_ERROR_NO_PACKAGE = 15700

OPEN_KEYS = (r"Software\Microsoft\Windows\CurrentVersion\Explorer\Accent",)
OPEN_KEYS_BUILD = 26100              # Windows 11 24H2; on build 20348 the key was still private


def family_name() -> str:
    """The package's family name (MuhammadMuneeb.SummitWallpapers_...), or "" when Summit runs from source."""
    length = wt.UINT(0)
    if kernel32.GetCurrentPackageFamilyName(ctypes.byref(length), None) == APPMODEL_ERROR_NO_PACKAGE:
        return ""
    name = ctypes.create_unicode_buffer(length.value)
    return name.value if kernel32.GetCurrentPackageFamilyName(ctypes.byref(length), name) == 0 else ""


def is_packaged() -> bool:
    return bool(family_name())


def reaches_windows(key: str) -> bool:
    """Does writing this HKEY_CURRENT_USER key change Windows, and not just a private copy that only Summit sees?"""
    return not is_packaged() or (key in OPEN_KEYS and sys.getwindowsversion().build >= OPEN_KEYS_BUILD)


def local_data(local_appdata: str) -> str:
    """The folder %LOCALAPPDATA% really is for this copy of Summit. In a package it is one inside the package's own
    data. Named in full, Explorer can read the picture copies Summit puts there, and Windows deletes them with the
    app."""
    name = family_name()
    return os.path.join(local_appdata, "Packages", name, "LocalCache", "Local") if name else local_appdata
