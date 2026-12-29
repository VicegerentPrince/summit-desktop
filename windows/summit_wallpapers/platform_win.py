"""Windows itself: the wallpaper, monitors, accent colours, theme, start-up, and the tray's helpers.

Everything Summit Wallpapers asks of Windows goes through here, with ctypes and winreg only, so the same code
serves the tray app, the `wall` command and the tests. Most of it is documented Windows interfaces
(IDesktopWallpaper, SHGetKnownFolderPath, EnumDisplaySettings, raw input, RegisterHotKey). The few registry
values Windows does not document are marked UNDOCUMENTED: a Windows update could change them, and the code
around them fails quietly so that the gallery and wallpaper switching keep working.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import errno
import os
import sys
import uuid
import winreg

from . import sandbox

ole32 = ctypes.windll.ole32
shell32 = ctypes.windll.shell32
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
dwmapi = ctypes.windll.dwmapi

LRESULT = ctypes.c_ssize_t
HKCU = winreg.HKEY_CURRENT_USER


# ---- COM ---------------------------------------------------------------------------------------------------

class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD), ("Data4", wt.BYTE * 8)]

    @classmethod
    def of(cls, text: str) -> "GUID":
        g = cls()
        ctypes.memmove(ctypes.byref(g), uuid.UUID(text).bytes_le, 16)
        return g


CLSCTX_ALL = 0x17
COINIT_MULTITHREADED = 0x0

ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wt.DWORD]
ole32.CoInitializeEx.restype = ctypes.c_long          # S_FALSE and RPC_E_CHANGED_MODE are both fine here
ole32.CoCreateInstance.argtypes = [ctypes.POINTER(GUID), ctypes.c_void_p, wt.DWORD, ctypes.POINTER(GUID),
                                   ctypes.POINTER(ctypes.c_void_p)]
ole32.CoCreateInstance.restype = ctypes.HRESULT        # raises OSError on failure
ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
ole32.CoTaskMemFree.restype = None


def com_init() -> None:
    """COM for this thread. A worker joins the multithreaded apartment; Qt's GUI thread already has its own
    (single-threaded) one, which CoInitializeEx reports as RPC_E_CHANGED_MODE: usable all the same."""
    ole32.CoInitializeEx(None, COINIT_MULTITHREADED)


def _take_string(p: ctypes.c_void_p) -> str:
    """A string COM allocated for us: copy it, then give the memory back."""
    if not p.value:
        return ""
    try:
        return ctypes.wstring_at(p.value)
    finally:
        ole32.CoTaskMemFree(p.value)


class _ComObject:
    def __init__(self, clsid: str, iid: str):
        com_init()
        self._p = ctypes.c_void_p()
        ole32.CoCreateInstance(ctypes.byref(GUID.of(clsid)), None, CLSCTX_ALL, ctypes.byref(GUID.of(iid)),
                               ctypes.byref(self._p))

    def _call(self, index: int, argtypes: tuple, *args, restype=ctypes.HRESULT):
        vtable = ctypes.cast(self._p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtable[index])(self._p, *args)

    def close(self) -> None:
        if self._p:
            self._call(2, (), restype=wt.ULONG)       # IUnknown::Release
            self._p = ctypes.c_void_p()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


# ---- the wallpaper (IDesktopWallpaper, Windows 8 and later) -------------------------------------------------

DWPOS_FILL = 4      # scaled to cover the screen, cropped: what the gallery draws behind its glass


class DesktopWallpaper(_ComObject):
    """Explorer's own wallpaper interface: per monitor, and it fades between pictures as Settings does."""

    def __init__(self):
        super().__init__("{C2CF3110-460E-4FC1-B9D0-8A1C0C9CC4BD}", "{B92B56A9-8B55-4E14-9A89-0199BBB6F93B}")

    def set(self, path: str, monitor: str | None = None) -> None:
        self._call(3, (wt.LPCWSTR, wt.LPCWSTR), monitor, path)

    def get(self, monitor: str | None = None) -> str:
        out = ctypes.c_void_p()
        self._call(4, (wt.LPCWSTR, ctypes.POINTER(ctypes.c_void_p)), monitor, ctypes.byref(out))
        return _take_string(out)

    def monitors(self) -> list[tuple[str, tuple[int, int, int, int]]]:
        """(device path, (left, top, right, bottom)) of each monitor that is attached now."""
        count = wt.UINT()
        self._call(6, (ctypes.POINTER(wt.UINT),), ctypes.byref(count))
        found = []
        for i in range(count.value):
            out = ctypes.c_void_p()
            self._call(5, (wt.UINT, ctypes.POINTER(ctypes.c_void_p)), i, ctypes.byref(out))
            mid = _take_string(out)
            rect = wt.RECT()
            try:
                if self._call(7, (wt.LPCWSTR, ctypes.POINTER(wt.RECT)), mid, ctypes.byref(rect)) != 0:
                    continue                          # S_FALSE: known, but not attached
            except OSError:
                continue
            found.append((mid, (rect.left, rect.top, rect.right, rect.bottom)))
        return found

    def primary(self) -> str | None:
        """The main screen's device path: Windows puts its top-left corner at (0, 0)."""
        for mid, (left, top, _r, _b) in self.monitors():
            if left == 0 and top == 0:
                return mid
        return None

    def position(self) -> int:
        out = ctypes.c_int()
        self._call(11, (ctypes.POINTER(ctypes.c_int),), ctypes.byref(out))
        return out.value

    def set_position(self, pos: int) -> None:
        self._call(10, (ctypes.c_int,), pos)


def set_wallpaper(path: str, monitor: str | None = None) -> None:
    """PATH on every monitor (or on MONITOR alone, a device id from screens()), filling each screen."""
    with DesktopWallpaper() as dw:
        if dw.position() != DWPOS_FILL:
            dw.set_position(DWPOS_FILL)
        dw.set(path, monitor)


def screens() -> list[str]:
    """The attached screens' device ids: the main one first (its corner is at 0, 0), then left to right."""
    with DesktopWallpaper() as dw:
        found = dw.monitors()
    found.sort(key=lambda m: (not (m[1][0] == 0 and m[1][1] == 0), m[1][0], m[1][1]))
    return [mid for mid, _rect in found]


def wallpapers() -> list[str]:
    """The picture on each attached screen."""
    with DesktopWallpaper() as dw:
        return [dw.get(mid) for mid, _rect in dw.monitors()]


def get_wallpaper() -> str:
    """The picture on the main screen ("" for a solid colour)."""
    with DesktopWallpaper() as dw:
        shared = dw.get(None)                         # the same picture everywhere: the usual case
        if shared:
            return shared
        main = dw.primary()
        return dw.get(main) if main else ""


# ---- Spotlight and slideshows (UNDOCUMENTED registry values) ---------------------------------------------------

WALLPAPERS_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Wallpapers"
SPOTLIGHT_KEY = r"Software\Microsoft\Windows\CurrentVersion\DesktopSpotlight\Settings"
BG_PICTURE, BG_SOLID, BG_SLIDESHOW, BG_SPOTLIGHT = 0, 1, 2, 3


def _read(key: str, name: str, default=None, root=HKCU):
    try:
        with winreg.OpenKey(root, key) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return default


def _read_typed(key: str, name: str, root=HKCU):
    """(value, type), or (None, None) when it is not there."""
    try:
        with winreg.OpenKey(root, key) as k:
            return winreg.QueryValueEx(k, name)
    except OSError:
        return None, None


def _write(key: str, name: str, value, kind=winreg.REG_DWORD, root=HKCU) -> None:
    if not sandbox.reaches_windows(key):
        # From the Store package this would only make a private copy: Windows would not change, and Summit would
        # from then on read its own copy instead of the real setting.
        raise PermissionError(errno.EACCES, "the Microsoft Store version may not change this Windows setting", key)
    with winreg.CreateKeyEx(root, key, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, kind, value)


def _delete(key: str, name: str, root=HKCU) -> None:
    if not sandbox.reaches_windows(key):
        return
    try:
        with winreg.OpenKey(root, key, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, name)
    except OSError:
        pass


def background_type() -> int:
    return int(_read(WALLPAPERS_KEY, "BackgroundType", BG_PICTURE) or 0)


def spotlight_enabled() -> bool:
    return background_type() == BG_SPOTLIGHT or _read(SPOTLIGHT_KEY, "EnabledState", 0) == 1


def picture_mode() -> bool:
    """Settings › Background back on "Picture", so a slideshow or Spotlight does not replace the picture just
    set. True when Spotlight was on: the gallery says once where to turn it back on. The Store version leaves
    these values alone."""
    was_spotlight = spotlight_enabled()
    if not sandbox.reaches_windows(WALLPAPERS_KEY):
        return was_spotlight
    try:
        if background_type() != BG_PICTURE:
            _write(WALLPAPERS_KEY, "BackgroundType", BG_PICTURE)
        if _read(SPOTLIGHT_KEY, "EnabledState", 0) == 1:
            _write(SPOTLIGHT_KEY, "EnabledState", 0)
    except OSError:
        pass
    return was_spotlight


# ---- folders and screens ------------------------------------------------------------------------------------

FOLDERID_PICTURES = "{33E28130-4E1E-4676-835A-98395C3BC3BB}"
shell32.SHGetKnownFolderPath.argtypes = [ctypes.POINTER(GUID), wt.DWORD, wt.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
shell32.SHGetKnownFolderPath.restype = ctypes.HRESULT


def known_folder(folder_id: str) -> str:
    """Where Windows really keeps a folder (Pictures may have moved to OneDrive or another drive)."""
    out = ctypes.c_void_p()
    shell32.SHGetKnownFolderPath(ctypes.byref(GUID.of(folder_id)), 0, None, ctypes.byref(out))
    return _take_string(out)


def pictures_folder() -> str:
    try:
        return known_folder(FOLDERID_PICTURES)
    except OSError:
        return os.path.join(os.path.expanduser("~"), "Pictures")


class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("DeviceName", wt.WCHAR * 32), ("DeviceString", wt.WCHAR * 128),
                ("StateFlags", wt.DWORD), ("DeviceID", wt.WCHAR * 128), ("DeviceKey", wt.WCHAR * 128)]


class DEVMODEW(ctypes.Structure):
    _fields_ = [("dmDeviceName", wt.WCHAR * 32), ("dmSpecVersion", wt.WORD), ("dmDriverVersion", wt.WORD),
                ("dmSize", wt.WORD), ("dmDriverExtra", wt.WORD), ("dmFields", wt.DWORD),
                ("dmPositionOrPaper", ctypes.c_byte * 16),
                ("dmColor", ctypes.c_short), ("dmDuplex", ctypes.c_short), ("dmYResolution", ctypes.c_short),
                ("dmTTOption", ctypes.c_short), ("dmCollate", ctypes.c_short), ("dmFormName", wt.WCHAR * 32),
                ("dmLogPixels", wt.WORD), ("dmBitsPerPel", wt.DWORD), ("dmPelsWidth", wt.DWORD),
                ("dmPelsHeight", wt.DWORD), ("dmDisplayFlags", wt.DWORD), ("dmDisplayFrequency", wt.DWORD),
                ("dmICMMethod", wt.DWORD), ("dmICMIntent", wt.DWORD), ("dmMediaType", wt.DWORD),
                ("dmDitherType", wt.DWORD), ("dmReserved1", wt.DWORD), ("dmReserved2", wt.DWORD),
                ("dmPanningWidth", wt.DWORD), ("dmPanningHeight", wt.DWORD)]


user32.EnumDisplayDevicesW.argtypes = [wt.LPCWSTR, wt.DWORD, ctypes.POINTER(DISPLAY_DEVICEW), wt.DWORD]
user32.EnumDisplayDevicesW.restype = wt.BOOL
user32.EnumDisplaySettingsW.argtypes = [wt.LPCWSTR, wt.DWORD, ctypes.POINTER(DEVMODEW)]
user32.EnumDisplaySettingsW.restype = wt.BOOL
ENUM_CURRENT_SETTINGS = 0xFFFFFFFF
DISPLAY_DEVICE_ATTACHED_TO_DESKTOP = 0x1


def screen_modes() -> list[tuple[int, int]]:
    """Each connected screen's real resolution, in pixels, whatever its scale: what pictures are sized for."""
    modes, i = [], 0
    dev = DISPLAY_DEVICEW()
    dev.cb = ctypes.sizeof(dev)
    while user32.EnumDisplayDevicesW(None, i, ctypes.byref(dev), 0):
        i += 1
        if not dev.StateFlags & DISPLAY_DEVICE_ATTACHED_TO_DESKTOP:
            continue
        mode = DEVMODEW()
        mode.dmSize = ctypes.sizeof(mode)
        if user32.EnumDisplaySettingsW(dev.DeviceName, ENUM_CURRENT_SETTINGS, ctypes.byref(mode)):
            modes.append((int(mode.dmPelsWidth), int(mode.dmPelsHeight)))
    return modes


# ---- theme and motion ---------------------------------------------------------------------------------------

PERSONALIZE_KEY = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
SPI_GETCLIENTAREAANIMATION = 0x1042
user32.SystemParametersInfoW.argtypes = [wt.UINT, wt.UINT, ctypes.c_void_p, wt.UINT]
user32.SystemParametersInfoW.restype = wt.BOOL


def apps_dark() -> bool:
    return _read(PERSONALIZE_KEY, "AppsUseLightTheme", 1) == 0


def taskbar_dark() -> bool:
    """The taskbar's own mode: the tray icon is drawn white on a dark taskbar, black on a light one."""
    return _read(PERSONALIZE_KEY, "SystemUsesLightTheme", 1) == 0


def animations_on() -> bool:
    """Settings › Accessibility › Visual effects › Animation effects."""
    on = wt.BOOL(True)
    user32.SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(on), 0)
    return bool(on.value)


# ---- accent colours (UNDOCUMENTED registry values; read through WinRT where possible) -------------------------
# Windows keeps an 8-colour palette: Light3, Light2, Light1, the accent, Dark1, Dark2, Dark3, and one spare.
# Dark mode fills controls with Light2 and puts black text on it; light mode fills them with Dark1, white text.

# Summit writes the three values in ACCENT_KEY and tells Windows; Windows then brings its own copies for title bars
# and older apps (DWM\AccentColor, ColorizationColor, ColorizationAfterglow) in line by itself.

ACCENT_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Accent"
DESKTOP_KEY = r"Control Panel\Desktop"
SHADES = ("light3", "light2", "light1", "accent", "dark1", "dark2", "dark3")
ACCENT_VALUES = ((DESKTOP_KEY, "AutoColorization"), (ACCENT_KEY, "AccentPalette"), (ACCENT_KEY, "AccentColorMenu"),
                 (ACCENT_KEY, "StartColorMenu"))


def _rgb(hex_colour: str) -> tuple[int, int, int]:
    return tuple(int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))


def _abgr(hex_colour: str) -> int:
    r, g, b = _rgb(hex_colour)
    return 0xFF000000 | b << 16 | g << 8 | r


def can_set_accent() -> bool:
    """Always from source; in the Store package from Windows 11 24H2 on (see sandbox.py)."""
    return sandbox.reaches_windows(ACCENT_KEY)


def accent_palette() -> dict[str, str]:
    """The accent shades Windows uses now, as #rrggbb (Windows' default blue when there is no palette)."""
    raw = _read(ACCENT_KEY, "AccentPalette")
    if not isinstance(raw, bytes) or len(raw) < 28:
        return dict(zip(SHADES, ("#99ebff", "#4cc2ff", "#0091f8", "#0078d4", "#0067c0", "#003e92", "#001a68")))
    return {name: "#%02x%02x%02x" % tuple(raw[i * 4:i * 4 + 3]) for i, name in enumerate(SHADES)}


def accent_state() -> dict:
    """Every value the accent is made of, exactly as stored, so it can be put back."""
    state = {}
    for key, name in ACCENT_VALUES:
        value, kind = _read_typed(key, name)
        state[f"{key}|{name}"] = None if value is None else {
            "kind": kind, "value": value.hex() if isinstance(value, bytes) else value}
    return state


def restore_accent_state(state: dict) -> None:
    for key, name in ACCENT_VALUES:
        saved = state.get(f"{key}|{name}")
        if not sandbox.reaches_windows(key):          # never changed, so there is nothing to put back
            continue
        if saved is None:
            _delete(key, name)
        else:
            value = bytes.fromhex(saved["value"]) if saved["kind"] == winreg.REG_BINARY else saved["value"]
            _write(key, name, value, saved["kind"])
    broadcast_colours()


def write_accent(shades: dict[str, str]) -> None:
    """Make SHADES (#rrggbb for each name in SHADES) the Windows accent, instead of Windows' automatic pick."""
    old = _read(ACCENT_KEY, "AccentPalette")
    old = old if isinstance(old, bytes) and len(old) == 32 else bytes(32)
    palette = bytearray(old)                          # each entry's fourth byte and the spare colour stay as they are
    for i, name in enumerate(SHADES):
        palette[i * 4:i * 4 + 3] = bytes(_rgb(shades[name]))
    _write(ACCENT_KEY, "AccentPalette", bytes(palette), winreg.REG_BINARY)
    _write(ACCENT_KEY, "AccentColorMenu", _abgr(shades["accent"]))
    _write(ACCENT_KEY, "StartColorMenu", _abgr(shades["dark1"]))
    if sandbox.reaches_windows(DESKTOP_KEY):          # the Store version asks you to do it: see accent_clash
        value, kind = _read_typed(DESKTOP_KEY, "AutoColorization")
        _write(DESKTOP_KEY, "AutoColorization", "0" if kind == winreg.REG_SZ else 0, kind or winreg.REG_DWORD)
    broadcast_colours()


def auto_accent() -> bool:
    """Is Windows' own "pick an accent from my background" on?"""
    return str(_read(DESKTOP_KEY, "AutoColorization", 0)) == "1"


def accent_clash() -> bool:
    """Windows picks an accent of its own at every new wallpaper, and Summit may not turn that off."""
    return auto_accent() and not sandbox.reaches_windows(DESKTOP_KEY)


HWND_BROADCAST = 0xFFFF
WM_SETTINGCHANGE = 0x001A
SMTO_ABORTIFHUNG = 0x0002
user32.SendMessageTimeoutW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, ctypes.c_wchar_p, wt.UINT, wt.UINT,
                                       ctypes.POINTER(ctypes.c_size_t)]
user32.SendMessageTimeoutW.restype = LRESULT


def broadcast(section: str) -> None:
    """Tell every window that a setting changed (the taskbar, Start and open apps redraw)."""
    result = ctypes.c_size_t()
    user32.SendMessageTimeoutW(HWND_BROADCAST, WM_SETTINGCHANGE, 0, section, SMTO_ABORTIFHUNG, 3000,
                               ctypes.byref(result))


def broadcast_colours() -> None:
    broadcast("ImmersiveColorSet")


def drop_jpeg_quality() -> bool:
    """Full quality used to set JPEGImportQuality to 100. Windows 11 ignores that value (it still saved wallpapers at
    about 85 %), so Summit now hands it a PNG instead (wall._desktop_copy). Take the old value away again; True when
    it was there."""
    if not sandbox.reaches_windows(DESKTOP_KEY) or str(_read(DESKTOP_KEY, "JPEGImportQuality", 0)) != "100":
        return False
    _delete(DESKTOP_KEY, "JPEGImportQuality")
    return True


# ---- start with Windows -----------------------------------------------------------------------------------------

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"


def starts_at_login(name: str) -> bool:
    if _read(RUN_KEY, name) is None:
        return False
    approved = _read(APPROVED_KEY, name)               # Task Manager's switch: an odd first byte means off
    return not (isinstance(approved, bytes) and approved[:1] and approved[0] & 1)


def set_start_at_login(name: str, command: str | None) -> None:
    """COMMAND runs at sign-in; None stops it. Also clears Task Manager's "disabled" mark."""
    _delete(APPROVED_KEY, name)
    if command:
        _write(RUN_KEY, name, command, winreg.REG_SZ)
    else:
        _delete(RUN_KEY, name)


# ---- identity, windows, the tray --------------------------------------------------------------------------------

def set_app_id(app_id: str) -> None:
    """Groups the app's windows and notifications under its own name, not "Python"."""
    try:
        shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(app_id))
    except OSError:
        pass


DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_DONOTROUND = 1
dwmapi.DwmSetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long


def _dwm_attribute(hwnd: int, attribute: int, value: int) -> None:
    v = ctypes.c_int(value)
    dwmapi.DwmSetWindowAttribute(wt.HWND(hwnd), attribute, ctypes.byref(v), ctypes.sizeof(v))


DWMWA_TRANSITIONS_FORCEDISABLED = 3


def square_corners(hwnd: int) -> None:
    """Windows 11 rounds top-level windows; the gallery draws its own shape. (No-op on Windows 10.)"""
    _dwm_attribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_DONOTROUND)


def no_window_animation(hwnd: int) -> None:
    """No fade from Windows when the gallery shows or hides: it pours in and out on its own springs."""
    _dwm_attribute(hwnd, DWMWA_TRANSITIONS_FORCEDISABLED, 1)


user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.SetForegroundWindow.restype = wt.BOOL


def bring_forward(hwnd: int) -> None:
    """Keyboard focus to the gallery. Windows allows it right after a click on the tray icon or the hotkey."""
    user32.SetForegroundWindow(wt.HWND(hwnd))


def dark_title_bar(hwnd: int, dark: bool) -> None:
    _dwm_attribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, int(dark))


NOTIFY_KEY = r"Control Panel\NotifyIconSettings"


def promote_tray_icon(exe_path: str, tooltip: str | None = None) -> bool:
    """Show the icon on the taskbar instead of in the hidden-icons menu (Windows 11; UNDOCUMENTED).
    Called once, on the first run: after that the choice in Settings › Taskbar is the user's. TOOLTIP tells
    this app's entry from other icons of the same program (every Python app shares pythonw.exe)."""
    exe = "\\" + os.path.basename(exe_path).lower()
    try:
        with winreg.OpenKey(HKCU, NOTIFY_KEY) as root:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, i)
                except OSError:
                    return False
                i += 1
                key = f"{NOTIFY_KEY}\\{sub}"
                path = _read(key, "ExecutablePath", "")
                tip = _read(key, "InitialTooltip", "")
                if (isinstance(path, str) and path.lower().endswith(exe)
                        and (tooltip is None or (isinstance(tip, str) and tip.startswith(tooltip)))):
                    _write(key, "IsPromoted", 1)
                    return True
    except OSError:
        return False


def tray_icon_hidden(tooltip: str) -> bool:
    """Is this app's icon behind the ^? (Windows 11; UNDOCUMENTED, only read.) False when Windows does not say. Each
    version of a Store app is a program of its own to Windows, in a folder of its own, which tells the entries apart."""
    folder = os.path.basename(os.path.dirname(os.path.dirname(sys.executable)))
    program = (folder if sandbox.is_packaged() else os.path.basename(sys.executable)).lower()
    try:
        with winreg.OpenKey(HKCU, NOTIFY_KEY) as root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                key = f"{NOTIFY_KEY}\\{winreg.EnumKey(root, i)}"
                if (program in str(_read(key, "ExecutablePath", "")).lower()
                        and str(_read(key, "InitialTooltip", "")).startswith(tooltip)):
                    return not _read(key, "IsPromoted", 0)
    except OSError:
        pass
    return False


class APPBARDATA(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uCallbackMessage", wt.UINT), ("uEdge", wt.UINT),
                ("rc", wt.RECT), ("lParam", wt.LPARAM)]


shell32.SHAppBarMessage.argtypes = [wt.DWORD, ctypes.POINTER(APPBARDATA)]
shell32.SHAppBarMessage.restype = ctypes.c_size_t
ABM_GETSTATE, ABM_GETTASKBARPOS = 0x4, 0x5
ABS_AUTOHIDE = 0x1
EDGE_LEFT, EDGE_TOP, EDGE_RIGHT, EDGE_BOTTOM = 0, 1, 2, 3


def taskbar() -> tuple[int, int, bool]:
    """The main taskbar: the screen edge it is on (the bottom one unless moved, as Windows 10 allows), how thick it is
    in real pixels, and whether it hides itself until the pointer comes to that edge."""
    data = APPBARDATA()
    data.cbSize = ctypes.sizeof(data)
    if not shell32.SHAppBarMessage(ABM_GETTASKBARPOS, ctypes.byref(data)):
        return EDGE_BOTTOM, 0, False
    edge, r = int(data.uEdge), data.rc
    thickness = r.bottom - r.top if edge in (EDGE_TOP, EDGE_BOTTOM) else r.right - r.left
    return edge, thickness, bool(shell32.SHAppBarMessage(ABM_GETSTATE, ctypes.byref(data)) & ABS_AUTOHIDE)


user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.WindowFromPoint.argtypes = [wt.POINT]
user32.WindowFromPoint.restype = wt.HWND
user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
user32.GetAncestor.restype = wt.HWND
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
user32.FindWindowW.restype = wt.HWND
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = wt.LONG
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
user32.MonitorFromWindow.restype = wt.HMONITOR
GA_ROOT, GWL_EXSTYLE, WS_EX_TOPMOST, MONITOR_DEFAULTTONEAREST = 2, -20, 0x8, 2
# the taskbar, those of other screens, and the hidden-icons flyout of Windows 11 and of Windows 10
TASKBARS = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "TopLevelWindowForOverflowXamlIsland",
            "NotifyIconOverflowWindow"}


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


user32.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.POINTER(MONITORINFO)]


def holds_icons(window: int) -> bool:
    """A taskbar, its hidden-icons flyout, or a taskbar of another make: always on top too, but never as large as the
    screen, as a game or a slide show is."""
    name = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(window, name, len(name))
    if name.value in TASKBARS:
        return True
    r, screen = wt.RECT(), MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    monitor = user32.MonitorFromWindow(window, MONITOR_DEFAULTTONEAREST)
    if not (user32.GetWindowLongW(window, GWL_EXSTYLE) & WS_EX_TOPMOST and user32.GetWindowRect(window, ctypes.byref(r))
            and user32.GetMonitorInfoW(monitor, ctypes.byref(screen))):
        return False
    s = screen.rcMonitor
    return not (r.left <= s.left and r.top <= s.top and r.right >= s.right and r.bottom >= s.bottom)


def double_click_time() -> float:
    """Seconds within which a second click makes a double click, as set in Windows."""
    return user32.GetDoubleClickTime() / 1000


def pointer() -> tuple[int, int]:
    """Where the pointer is, in real pixels."""
    at = wt.POINT()
    user32.GetCursorPos(ctypes.byref(at))
    return at.x, at.y


def taskbar_under_pointer() -> int | None:
    """The bar the pointer is on. None when another window is in front of it there, or where a taskbar that hides itself
    would come up."""
    window = user32.WindowFromPoint(wt.POINT(*pointer()))
    root = user32.GetAncestor(window, GA_ROOT) if window else None
    return root if root and holds_icons(root) else None


def main_taskbar() -> int | None:
    return user32.FindWindowW("Shell_TrayWnd", None)


# ---- a hidden window for system messages: broadcasts, the hotkey, the mouse wheel over the tray icon -------------

WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
                ("lpszClassName", wt.LPCWSTR), ("hIconSm", wt.HICON)]


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", wt.USHORT), ("usUsage", wt.USHORT), ("dwFlags", wt.DWORD), ("hwndTarget", wt.HWND)]


class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", wt.DWORD), ("dwSize", wt.DWORD), ("hDevice", wt.HANDLE), ("wParam", wt.WPARAM)]


class _MouseButtons(ctypes.Structure):
    _fields_ = [("usButtonFlags", wt.USHORT), ("usButtonData", ctypes.c_short)]


class _MouseButtonsUnion(ctypes.Union):
    _anonymous_ = ("buttons",)
    _fields_ = [("ulButtons", wt.ULONG), ("buttons", _MouseButtons)]


class RAWMOUSE(ctypes.Structure):
    # as in winuser.h: the union holds a ULONG, so it starts 4-aligned, after two bytes of padding
    _anonymous_ = ("u",)
    _fields_ = [("usFlags", wt.USHORT), ("u", _MouseButtonsUnion), ("ulRawButtons", wt.ULONG),
                ("lLastX", wt.LONG), ("lLastY", wt.LONG), ("ulExtraInformation", wt.ULONG)]


class RAWINPUT_MOUSE(ctypes.Structure):
    _fields_ = [("header", RAWINPUTHEADER), ("mouse", RAWMOUSE)]


user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wt.ATOM
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
user32.CreateWindowExW.restype = wt.HWND
user32.DestroyWindow.argtypes = [wt.HWND]
user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.RegisterHotKey.restype = wt.BOOL
user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
user32.RegisterRawInputDevices.argtypes = [ctypes.POINTER(RAWINPUTDEVICE), wt.UINT, wt.UINT]
user32.RegisterRawInputDevices.restype = wt.BOOL
user32.GetRawInputData.argtypes = [wt.HANDLE, wt.UINT, ctypes.c_void_p, ctypes.POINTER(wt.UINT), wt.UINT]
user32.GetRawInputData.restype = wt.UINT
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
kernel32.GetModuleHandleW.restype = wt.HMODULE

WM_HOTKEY = 0x0312
WM_INPUT = 0x00FF
SPI_SETDESKWALLPAPER = 0x0014
SPI_SETCLIENTAREAANIMATION = 0x1043
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
RIDEV_REMOVE, RIDEV_INPUTSINK = 0x1, 0x100
RID_INPUT = 0x10000003
RIM_TYPEMOUSE = 0
RI_MOUSE_WHEEL = 0x0400
WS_POPUP = 0x80000000
WS_EX_TOOLWINDOW = 0x80


class MessageWindow:
    """A hidden top-level window on the thread that makes it (Qt's GUI thread, whose event loop dispatches
    its messages). A message-only window would miss broadcasts, so this one is an ordinary, never-shown window.

    on_message(msg, wparam, lparam) returns a result to stop there, or None to let Windows handle it.
    """

    _class_atom = None

    def __init__(self, on_message):
        self.on_message = on_message
        self._proc = WNDPROC(self._wndproc)           # kept alive as long as the window
        instance = kernel32.GetModuleHandleW(None)
        name = f"SummitWallpapers{id(self)}"
        cls = WNDCLASSEXW()
        cls.cbSize = ctypes.sizeof(cls)
        cls.lpfnWndProc = self._proc
        cls.hInstance = instance
        cls.lpszClassName = name
        if not user32.RegisterClassExW(ctypes.byref(cls)):
            raise ctypes.WinError()
        self.hwnd = user32.CreateWindowExW(WS_EX_TOOLWINDOW, name, "Summit Wallpapers", WS_POPUP,
                                           0, 0, 0, 0, None, None, instance, None)
        if not self.hwnd:
            raise ctypes.WinError()
        self._mouse = False
        self._buffer = ctypes.create_string_buffer(ctypes.sizeof(RAWINPUT_MOUSE) + 64)

    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            result = self.on_message(msg, wparam, lparam)
        except Exception:                             # never let an error escape into Windows' call
            import traceback
            traceback.print_exc()
            result = None
        return result if result is not None else user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def hotkey(self, ident: int, modifiers: int, key: int) -> bool:
        user32.UnregisterHotKey(self.hwnd, ident)
        return bool(key) and bool(user32.RegisterHotKey(self.hwnd, ident, modifiers | MOD_NOREPEAT, key))

    def drop_hotkey(self, ident: int) -> None:
        user32.UnregisterHotKey(self.hwnd, ident)

    def watch_mouse(self, on: bool) -> None:
        """Raw mouse input, also while another app has the focus. Only switched on while the pointer is over
        the tray icon: raw input never delays the system's own mouse, but every move would wake this app."""
        if on == self._mouse:
            return
        dev = RAWINPUTDEVICE(1, 2, RIDEV_INPUTSINK if on else RIDEV_REMOVE, self.hwnd if on else None)
        if user32.RegisterRawInputDevices(ctypes.byref(dev), 1, ctypes.sizeof(dev)):
            self._mouse = on

    def wheel(self, lparam) -> int:
        """The wheel turn carried by a WM_INPUT message, in 1/120 notches (0 for anything else)."""
        size = wt.UINT(ctypes.sizeof(self._buffer))
        got = user32.GetRawInputData(wt.HANDLE(lparam), RID_INPUT, self._buffer, ctypes.byref(size),
                                     ctypes.sizeof(RAWINPUTHEADER))
        if got == 0xFFFFFFFF or got < ctypes.sizeof(RAWINPUT_MOUSE):
            return 0
        data = RAWINPUT_MOUSE.from_buffer(self._buffer)
        if data.header.dwType != RIM_TYPEMOUSE or not data.mouse.usButtonFlags & RI_MOUSE_WHEEL:
            return 0
        return int(data.mouse.usButtonData)

    def close(self) -> None:
        self.watch_mouse(False)
        if self.hwnd:
            user32.DestroyWindow(self.hwnd)
            self.hwnd = None


def setting_name(lparam) -> str:
    """The section named by a WM_SETTINGCHANGE message ("ImmersiveColorSet", "Environment", ...)."""
    try:
        return ctypes.wstring_at(lparam) if lparam else ""
    except (OSError, ValueError):
        return ""
