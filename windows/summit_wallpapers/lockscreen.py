"""The lock screen picture, through Windows' own interface for it (Windows.System.UserProfile.LockScreen).

It is a WinRT class, called here with ctypes and combase.dll rather than a Python binding package: those
packages ship unsigned DLLs, which Smart App Control blocks. The calls are asynchronous in WinRT; each one is
waited for here, on the worker thread that asked.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import time

from .platform_win import GUID

combase = ctypes.windll.combase
combase.RoInitialize.argtypes = [ctypes.c_int]
combase.RoInitialize.restype = ctypes.c_long            # S_FALSE / RPC_E_CHANGED_MODE are fine
combase.WindowsCreateString.argtypes = [wt.LPCWSTR, wt.UINT, ctypes.POINTER(ctypes.c_void_p)]
combase.WindowsCreateString.restype = ctypes.HRESULT
combase.WindowsDeleteString.argtypes = [ctypes.c_void_p]
combase.WindowsDeleteString.restype = ctypes.HRESULT
combase.WindowsGetStringRawBuffer.argtypes = [ctypes.c_void_p, ctypes.POINTER(wt.UINT)]
combase.WindowsGetStringRawBuffer.restype = ctypes.c_void_p
combase.RoGetActivationFactory.argtypes = [ctypes.c_void_p, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
combase.RoGetActivationFactory.restype = ctypes.HRESULT

RO_INIT_MULTITHREADED = 1
IID_LOCK_SCREEN_STATICS = "{3EE9D3AD-B607-40AE-B426-7631D9821269}"
IID_STORAGE_FILE_STATICS = "{5984C710-DAF2-43C8-8BB4-A4D3EACFD03F}"
IID_ASYNC_INFO = "{00000036-0000-0000-C000-000000000046}"
STARTED, COMPLETED, CANCELED, ERROR = 0, 1, 2, 3


class _HString:
    def __init__(self, text: str):
        self.handle = ctypes.c_void_p()
        combase.WindowsCreateString(text, len(text), ctypes.byref(self.handle))

    def __enter__(self):
        return self.handle

    def __exit__(self, *exc):
        combase.WindowsDeleteString(self.handle)


def _hstring_text(handle: ctypes.c_void_p) -> str:
    if not handle.value:
        return ""
    length = wt.UINT()
    raw = combase.WindowsGetStringRawBuffer(handle, ctypes.byref(length))
    text = ctypes.wstring_at(raw, length.value) if raw else ""
    combase.WindowsDeleteString(handle)
    return text


class _Object:
    """An IInspectable pointer: methods by vtable index (0-2 IUnknown, 3-5 IInspectable, interface from 6)."""

    def __init__(self, pointer: ctypes.c_void_p):
        self.p = pointer

    def call(self, index: int, argtypes: tuple, *args, restype=ctypes.HRESULT):
        vtable = ctypes.cast(self.p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtable[index])(self.p, *args)

    def query(self, iid: str) -> "_Object":
        out = ctypes.c_void_p()
        self.call(0, (ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)), ctypes.byref(GUID.of(iid)),
                  ctypes.byref(out))
        return _Object(out)

    def release(self) -> None:
        if self.p:
            self.call(2, (), restype=wt.ULONG)
            self.p = ctypes.c_void_p()


def _factory(class_name: str, iid: str) -> _Object:
    combase.RoInitialize(RO_INIT_MULTITHREADED)
    out = ctypes.c_void_p()
    with _HString(class_name) as name:
        combase.RoGetActivationFactory(name, ctypes.byref(GUID.of(iid)), ctypes.byref(out))
    return _Object(out)


def _wait(operation: _Object, timeout: float) -> None:
    """Until an IAsyncOperation / IAsyncAction finishes; raises if it failed or took too long."""
    info = operation.query(IID_ASYNC_INFO)
    try:
        status = ctypes.c_int(STARTED)
        deadline = time.monotonic() + timeout
        while True:
            info.call(7, (ctypes.POINTER(ctypes.c_int),), ctypes.byref(status))
            if status.value != STARTED:
                break
            if time.monotonic() > deadline:
                info.call(9, ())                      # Cancel
                raise TimeoutError("Windows did not finish in time")
            time.sleep(0.01)
        if status.value != COMPLETED:
            code = ctypes.c_long()
            info.call(8, (ctypes.POINTER(ctypes.c_long),), ctypes.byref(code))
            raise ctypes.WinError(code.value & 0xFFFFFFFF if code.value else None)
    finally:
        info.release()


def set_lock_screen(path: str, timeout: float = 20) -> None:
    """Show PATH on the lock screen (Settings › Personalization › Lock screen becomes "Picture")."""
    files = _factory("Windows.Storage.StorageFile", IID_STORAGE_FILE_STATICS)
    lock = _factory("Windows.System.UserProfile.LockScreen", IID_LOCK_SCREEN_STATICS)
    operation = file = action = None
    try:
        out = ctypes.c_void_p()
        with _HString(path) as name:
            files.call(6, (ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)), name, ctypes.byref(out))
        operation = _Object(out)                      # IAsyncOperation<StorageFile>
        _wait(operation, timeout)
        result = ctypes.c_void_p()
        operation.call(8, (ctypes.POINTER(ctypes.c_void_p),), ctypes.byref(result))
        file = _Object(result)                        # StorageFile, as its default interface IStorageFile
        out = ctypes.c_void_p()
        lock.call(8, (ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)), file.p, ctypes.byref(out))
        action = _Object(out)                         # IAsyncAction
        _wait(action, timeout)
        action.call(8, ())                            # GetResults: raises what went wrong, if anything did
    finally:
        for obj in (action, file, operation, lock, files):
            if obj is not None:
                obj.release()


def lock_screen_image() -> str:
    """The lock screen picture's address (a file: or ms-appdata: URI), or "" when Windows has none to give."""
    lock = _factory("Windows.System.UserProfile.LockScreen", IID_LOCK_SCREEN_STATICS)
    try:
        out = ctypes.c_void_p()
        lock.call(6, (ctypes.POINTER(ctypes.c_void_p),), ctypes.byref(out))
        if not out.value:
            return ""
        uri = _Object(out)
        try:
            text = ctypes.c_void_p()
            uri.call(6, (ctypes.POINTER(ctypes.c_void_p),), ctypes.byref(text))     # AbsoluteUri
            return _hstring_text(text)
        finally:
            uri.release()
    finally:
        lock.release()
