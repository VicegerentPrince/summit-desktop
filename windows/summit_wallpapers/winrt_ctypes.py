"""Windows' WinRT interfaces, called with ctypes and combase.dll.

Python's WinRT binding packages ship unsigned DLLs, which Smart App Control blocks; these few calls need none.
Asynchronous WinRT calls are waited for on the thread that made them.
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
IID_ASYNC_INFO = "{00000036-0000-0000-C000-000000000046}"
STARTED, COMPLETED, CANCELED, ERROR = 0, 1, 2, 3


class HString:
    def __init__(self, text: str):
        self.handle = ctypes.c_void_p()
        combase.WindowsCreateString(text, len(text), ctypes.byref(self.handle))

    def __enter__(self):
        return self.handle

    def __exit__(self, *exc):
        combase.WindowsDeleteString(self.handle)


def hstring_text(handle: ctypes.c_void_p) -> str:
    if not handle.value:
        return ""
    length = wt.UINT()
    raw = combase.WindowsGetStringRawBuffer(handle, ctypes.byref(length))
    text = ctypes.wstring_at(raw, length.value) if raw else ""
    combase.WindowsDeleteString(handle)
    return text


class Object:
    """An IInspectable pointer: methods by vtable index (0-2 IUnknown, 3-5 IInspectable, interface from 6)."""

    def __init__(self, pointer: ctypes.c_void_p):
        self.p = pointer

    def call(self, index: int, argtypes: tuple, *args, restype=ctypes.HRESULT):
        vtable = ctypes.cast(self.p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtable[index])(self.p, *args)

    def query(self, iid: str) -> "Object":
        out = ctypes.c_void_p()
        self.call(0, (ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)), ctypes.byref(GUID.of(iid)),
                  ctypes.byref(out))
        return Object(out)

    def release(self) -> None:
        if self.p:
            self.call(2, (), restype=wt.ULONG)
            self.p = ctypes.c_void_p()


def factory(class_name: str, iid: str) -> Object:
    combase.RoInitialize(RO_INIT_MULTITHREADED)
    out = ctypes.c_void_p()
    with HString(class_name) as name:
        combase.RoGetActivationFactory(name, ctypes.byref(GUID.of(iid)), ctypes.byref(out))
    return Object(out)


def state(operation: Object) -> int:
    """How far an asynchronous operation is: STARTED, COMPLETED, CANCELED or ERROR."""
    info, now = operation.query(IID_ASYNC_INFO), ctypes.c_int()
    try:
        info.call(7, (ctypes.POINTER(ctypes.c_int),), ctypes.byref(now))
        return now.value
    finally:
        info.release()


def wait(operation: Object, timeout: float) -> None:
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


