"""Summit's own button on the taskbar, for the copy from the Microsoft Store.

No app can put itself there. It can ask, Windows then asks you, and only your Yes does it. On Windows 11 every app may
ask since the update of January 2026 (KB5074105); an older Windows refuses, and so does Windows Server.

The button does what the tray icon does: a click opens the gallery above it, the wheel changes the wallpaper, and a
right click offers what people need most from the tray icon's menu. Where it is, Windows says through UI Automation,
which gives every button on the taskbar its app's name, for screen readers.

The interface IDs and the order of the methods come from Windows' own metadata (Windows.UI.winmd) and from
UIAutomationClient.h.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging

from .platform_win import CLSCTX_ALL, GUID, com_init, ole32
from .winrt_ctypes import COMPLETED, STARTED, HString, Object, factory, state, wait

log = logging.getLogger("summit.taskbar")

# what a right click on the button offers: the word start.py is given, what the user reads, and the glyph beside it,
# which build_package.py draws into the package's Assets
MENU = (("random", "Random wallpaper", "arrow-shuffle"), ("next", "Next wallpaper", "arrow-right"),
        ("settings", "Settings", "settings"))

IID_TASKBAR_STATICS = "{DB32AB74-DE52-4FE6-B7B6-95FF9F8395DF}"
IID_TASKBAR_FOR_DESKTOP_APPS = "{CDFEFD63-E879-4134-B9A7-8283F05F9480}"      # a marker, with no methods
IID_LIMITED_FEATURES = "{8BE612D4-302B-5FBF-A632-1A99E43E8925}"
IID_JUMP_LIST_STATICS = "{A7E0C681-E67E-4B74-8250-3F322C4D92C3}"
IID_JUMP_LIST_ITEM_STATICS = "{F1BFC4E8-C7AA-49CB-8DDE-ECFCCD7AD7E4}"
IID_URI_FACTORY = "{44A9796F-723E-4FDF-A218-033E75B0C084}"
CLSID_UI_AUTOMATION = "{FF48DBA4-60EF-4201-AA87-54103EEF594E}"
IID_UI_AUTOMATION = "{30CBE57D-D9D0-452A-AB13-7AC5AC4825EE}"
FEATURE_UNAVAILABLE = 0
AUTOMATION_ID, DESCENDANTS, VT_BSTR = 30011, 4, 8

POINTER = ctypes.POINTER(ctypes.c_void_p)
ctypes.windll.kernel32.GetCurrentApplicationUserModelId.argtypes = [ctypes.POINTER(wt.UINT), wt.LPWSTR]
oleaut32 = ctypes.WinDLL("oleaut32")
oleaut32.SysAllocString.argtypes, oleaut32.SysAllocString.restype = [wt.LPCWSTR], ctypes.c_void_p
oleaut32.SysFreeString.argtypes, oleaut32.SysFreeString.restype = [ctypes.c_void_p], None


class VARIANT(ctypes.Structure):
    _fields_ = [("kind", wt.WORD), ("_reserved", wt.WORD * 3), ("value", ctypes.c_void_p), ("_more", ctypes.c_void_p)]


def _object(source: Object, index: int, types: tuple = (), *args) -> Object:
    """Call a method that hands back another object."""
    out = ctypes.c_void_p()
    source.call(index, (*types, POINTER), *args, ctypes.byref(out))
    return Object(out)


def _flag(source: Object, index: int) -> bool:
    out = ctypes.c_ubyte()
    source.call(index, (ctypes.POINTER(ctypes.c_ubyte),), ctypes.byref(out))
    return bool(out.value)


def app_id() -> str:
    """The name Windows knows the installed app by; "" when Summit runs from source."""
    size = wt.UINT(256)
    name = ctypes.create_unicode_buffer(size.value)
    return name.value if ctypes.windll.kernel32.GetCurrentApplicationUserModelId(ctypes.byref(size), name) == 0 else ""


# ---- asking for the button ----------------------------------------------------------------------------------------

def _manager() -> Object:
    name = "Windows.UI.Shell.TaskbarManager"
    factory(name, IID_TASKBAR_FOR_DESKTOP_APPS).release()      # missing: this Windows keeps the rest from desktop apps
    statics = factory(name, IID_TASKBAR_STATICS)
    try:
        return _object(statics, 6)                             # GetDefault
    finally:
        statics.release()


def may_ask() -> bool:
    """Would Windows let Summit ask? Not an older one (see above), nor where an administrator fixed the taskbar."""
    try:
        features = factory("Windows.ApplicationModel.LimitedAccessFeatures", IID_LIMITED_FEATURES)
        with HString("com.microsoft.windows.taskbar.pin") as feature, HString("") as no_token, HString("") as no_text:
            result = _object(features, 6, (ctypes.c_void_p,) * 3, feature, no_token, no_text)     # TryUnlockFeature
        status = ctypes.c_int()
        result.call(7, (ctypes.POINTER(ctypes.c_int),), ctypes.byref(status))                     # Status
        result.release()
        features.release()
        if status.value == FEATURE_UNAVAILABLE:
            return False
        manager = _manager()
        try:
            return _flag(manager, 6) and _flag(manager, 7)     # IsSupported, IsPinningAllowed
        finally:
            manager.release()
    except OSError as e:
        log.info("no asking for the taskbar here: %s", e)
        return False


def pinned() -> bool:
    """Is Summit on the taskbar? Waits for Windows, so not for the thread that draws."""
    try:
        manager = _manager()
        try:
            operation = _object(manager, 8)                    # IsCurrentAppPinnedAsync
        finally:
            manager.release()
        try:
            wait(operation, 10)
            return _flag(operation, 8)                         # GetResults
        finally:
            operation.release()
    except OSError as e:
        log.info("on the taskbar or not: %s", e)
        return False


class Question:
    """Windows asks the user, beside the clock: "Would you like to pin Summit Wallpapers to your taskbar?" To be made on
    the thread that draws, with one of Summit's windows in front."""

    def __init__(self):
        manager = _manager()
        try:
            self._operation = _object(manager, 10)             # RequestPinCurrentAppAsync
        finally:
            manager.release()

    def answer(self) -> bool | None:
        """None as long as there is none."""
        now = state(self._operation)
        if now == STARTED:
            return None
        return now == COMPLETED and _flag(self._operation, 8)

    def close(self) -> None:
        self._operation.release()


# ---- the button itself --------------------------------------------------------------------------------------------

class Button:
    """Finds Summit's button. Made and used on one thread, and not the one that draws: Explorer may take its time."""

    def __init__(self, app: str):
        com_init()
        out = ctypes.c_void_p()
        ole32.CoCreateInstance(ctypes.byref(GUID.of(CLSID_UI_AUTOMATION)), None, CLSCTX_ALL,
                               ctypes.byref(GUID.of(IID_UI_AUTOMATION)), ctypes.byref(out))
        self._automation = Object(out)
        # as Windows 11 writes it, or Windows 10
        names = self._named("Appid: " + app), self._named(app)
        self._its = _object(self._automation, 28, (ctypes.c_void_p,) * 2, *(n.p for n in names))    # CreateOrCondition

    def _named(self, automation_id: str) -> Object:
        text = oleaut32.SysAllocString(automation_id)
        try:
            wanted = VARIANT(kind=VT_BSTR, value=text)
            return _object(self._automation, 23, (ctypes.c_int, VARIANT), AUTOMATION_ID, wanted)    # CreatePropertyCondition
        finally:
            oleaut32.SysFreeString(text)

    def place(self, taskbar: int) -> tuple[int, int, int, int] | None:
        """Its left, top, right and bottom on this TASKBAR (a window), in real pixels; None when it is not there."""
        bar = _object(self._automation, 6, (wt.HWND,), taskbar)                                     # ElementFromHandle
        try:
            button = _object(bar, 5, (ctypes.c_int, ctypes.c_void_p), DESCENDANTS, self._its.p)     # FindFirst
        finally:
            bar.release()
        if not button.p:
            return None
        r = wt.RECT()
        try:
            button.call(43, (ctypes.POINTER(wt.RECT),), ctypes.byref(r))                            # its rectangle now
        finally:
            button.release()
        return (r.left, r.top, r.right, r.bottom) if r.right > r.left else None


def set_menu() -> None:
    """Give the button its right-click menu. At every start: it takes a moment, and a new version may bring a new one."""
    try:
        lists = factory("Windows.UI.StartScreen.JumpList", IID_JUMP_LIST_STATICS)
        if not _flag(lists, 7):                                # IsSupported
            return
        loading = _object(lists, 6)                            # LoadCurrentAsync
        wait(loading, 10)
        jump_list = _object(loading, 8)
        entries = _object(jump_list, 6)                        # Items
        entries.call(15, ())                                   # Clear
        makers = factory("Windows.UI.StartScreen.JumpListItem", IID_JUMP_LIST_ITEM_STATICS)
        addresses = factory("Windows.Foundation.Uri", IID_URI_FACTORY)
        for word, text, _glyph in MENU:
            with HString(word) as w, HString(text) as t, HString(f"ms-appx:///Assets/Menu-{word}.png") as picture:
                entry = _object(makers, 6, (ctypes.c_void_p,) * 2, w, t)       # CreateWithArguments
                address = _object(addresses, 6, (ctypes.c_void_p,), picture)
                entry.call(16, (ctypes.c_void_p,), address.p)                  # Logo
                address.release()
            entries.call(13, (ctypes.c_void_p,), entry.p)      # Append
            entry.release()
        wait(_object(jump_list, 9), 10)                        # SaveAsync
    except OSError as e:
        log.info("no menu for the button: %s", e)
