"""Running as a Microsoft Store app (an MSIX package): what changes.

  - Windows starts it at sign-in through the package's startup task, which the user can also switch in
    Settings › Apps › Startup; the Run key of an ordinary app would not take.
  - Started that way, it stays in the tray; started from the Start menu, it opens the gallery.
  - The Store updates it.

The interface IDs and method order come from Windows' own metadata (Windows.ApplicationModel.winmd).
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging

from .winrt_ctypes import HString, Object, factory, wait

log = logging.getLogger("summit.package")
kernel32 = ctypes.windll.kernel32
kernel32.GetCurrentPackageFullName.argtypes = [ctypes.POINTER(wt.UINT), wt.LPWSTR]
kernel32.GetCurrentPackageFullName.restype = ctypes.c_long
APPMODEL_ERROR_NO_PACKAGE = 15700

STARTUP_TASK_ID = "SummitWallpapersStartup"       # as in AppxManifest.xml
IID_STARTUP_TASK_STATICS = "{EE5B60BD-A148-41A7-B26E-E8B88A1E62F8}"
IID_STARTUP_TASK = "{F75C23C8-B5F2-4F6C-88DD-36CB1D599D17}"
IID_APP_INSTANCE_STATICS = "{9D11E77F-9EA6-47AF-A6EC-46784C5BA254}"
IID_ACTIVATED_EVENT_ARGS = "{CF651713-CD08-4FD8-B697-A281B6544E2E}"
ACTIVATION_STARTUP_TASK = 1020
STATE_ENABLED, STATE_ENABLED_BY_POLICY = 2, 4


def is_packaged() -> bool:
    length = wt.UINT(0)
    return kernel32.GetCurrentPackageFullName(ctypes.byref(length), None) != APPMODEL_ERROR_NO_PACKAGE


def started_at_sign_in() -> bool:
    """Did Windows start this copy through the package's startup task?"""
    try:
        statics = factory("Windows.ApplicationModel.AppInstance", IID_APP_INSTANCE_STATICS)
        out = ctypes.c_void_p()
        statics.call(7, (ctypes.POINTER(ctypes.c_void_p),), ctypes.byref(out))      # GetActivatedEventArgs
        statics.release()
        if not out.value:
            return False
        args = Object(out)
        kind = ctypes.c_int()
        args.call(6, (ctypes.POINTER(ctypes.c_int),), ctypes.byref(kind))            # Kind
        args.release()
        return kind.value == ACTIVATION_STARTUP_TASK
    except OSError as e:
        log.warning("activation kind: %s", e)
        return False


def _startup_task() -> Object:
    statics = factory("Windows.ApplicationModel.StartupTask", IID_STARTUP_TASK_STATICS)
    try:
        out = ctypes.c_void_p()
        with HString(STARTUP_TASK_ID) as name:
            statics.call(7, (ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)), name, ctypes.byref(out))  # GetAsync
        operation = Object(out)
        wait(operation, 10)
        task = ctypes.c_void_p()
        operation.call(8, (ctypes.POINTER(ctypes.c_void_p),), ctypes.byref(task))   # GetResults
        operation.release()
        return Object(task)
    finally:
        statics.release()


def startup_enabled() -> bool:
    try:
        task = _startup_task()
        state = ctypes.c_int()
        task.call(8, (ctypes.POINTER(ctypes.c_int),), ctypes.byref(state))           # State
        task.release()
        return state.value in (STATE_ENABLED, STATE_ENABLED_BY_POLICY)
    except OSError as e:
        log.warning("startup task: %s", e)
        return False


def set_startup(on: bool) -> bool:
    """Ask Windows to start the app at sign-in (it may refuse when the user turned it off in Settings)."""
    try:
        task = _startup_task()
        if on:
            out = ctypes.c_void_p()
            task.call(6, (ctypes.POINTER(ctypes.c_void_p),), ctypes.byref(out))      # RequestEnableAsync
            operation = Object(out)
            wait(operation, 30)
            state = ctypes.c_int()
            operation.call(8, (ctypes.POINTER(ctypes.c_int),), ctypes.byref(state))
            operation.release()
            task.release()
            return state.value in (STATE_ENABLED, STATE_ENABLED_BY_POLICY)
        task.call(7, ())                                                             # Disable
        task.release()
        return False
    except OSError as e:
        log.warning("startup task: %s", e)
        return startup_enabled()
