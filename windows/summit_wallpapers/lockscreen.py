"""The lock screen picture, through Windows' own interface for it (Windows.System.UserProfile.LockScreen).

It is a WinRT class, called here with ctypes and combase.dll rather than a Python binding package: those
packages ship unsigned DLLs, which Smart App Control blocks. The calls are asynchronous in WinRT; each one is
waited for here, on the worker thread that asked.
"""
from __future__ import annotations

import ctypes

from .winrt_ctypes import HString, Object, factory, hstring_text, wait

IID_LOCK_SCREEN_STATICS = "{3EE9D3AD-B607-40AE-B426-7631D9821269}"
IID_STORAGE_FILE_STATICS = "{5984C710-DAF2-43C8-8BB4-A4D3EACFD03F}"


def set_lock_screen(path: str, timeout: float = 20) -> None:
    """Show PATH on the lock screen (Settings › Personalization › Lock screen becomes "Picture")."""
    files = factory("Windows.Storage.StorageFile", IID_STORAGE_FILE_STATICS)
    lock = factory("Windows.System.UserProfile.LockScreen", IID_LOCK_SCREEN_STATICS)
    operation = file = action = None
    try:
        out = ctypes.c_void_p()
        with HString(path) as name:
            files.call(6, (ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)), name, ctypes.byref(out))
        operation = Object(out)                      # IAsyncOperation<StorageFile>
        wait(operation, timeout)
        result = ctypes.c_void_p()
        operation.call(8, (ctypes.POINTER(ctypes.c_void_p),), ctypes.byref(result))
        file = Object(result)                        # StorageFile, as its default interface IStorageFile
        out = ctypes.c_void_p()
        lock.call(8, (ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)), file.p, ctypes.byref(out))
        action = Object(out)                         # IAsyncAction
        wait(action, timeout)
        action.call(8, ())                            # GetResults: raises what went wrong, if anything did
    finally:
        for obj in (action, file, operation, lock, files):
            if obj is not None:
                obj.release()


def lock_screen_image() -> str:
    """The lock screen picture's address (a file: or ms-appdata: URI), or "" when Windows has none to give."""
    lock = factory("Windows.System.UserProfile.LockScreen", IID_LOCK_SCREEN_STATICS)
    try:
        out = ctypes.c_void_p()
        lock.call(6, (ctypes.POINTER(ctypes.c_void_p),), ctypes.byref(out))
        if not out.value:
            return ""
        uri = Object(out)
        try:
            text = ctypes.c_void_p()
            uri.call(6, (ctypes.POINTER(ctypes.c_void_p),), ctypes.byref(text))     # AbsoluteUri
            return hstring_text(text)
        finally:
            uri.release()
    finally:
        lock.release()
