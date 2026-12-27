"""What the gallery asks of Windows and of `wall`: the QML singleton Summit.Native.Backend.

On Plasma, the gallery runs `wall` as a separate command and reads Plasma's theme and settings. Here one object
does all of that for it:
  - runs wall commands on worker threads (switches in order on one of them, everything else on a small pool)
    and answers with done(tag, code, output, error), the same tags the Plasma widget's main.qml uses;
  - the lock screen and accent follow 1.5 s after the last of several quick switches, not after each one;
  - Windows' accent colour, dark mode and "Animation effects" setting, live;
  - where the gallery goes: beside the tray icon, above the taskbar, on whichever screen and edge it is;
  - the settings the Settings window shows, and "Change automatically".
"""
from __future__ import annotations

import datetime
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import Property, QObject, QPoint, QRect, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QDesktopServices, QFontDatabase, QGuiApplication

from . import icons, platform_win, wall
from .version import HOMEPAGE, VERSION

log = logging.getLogger("summit.backend")
SWITCH_TAGS = {"set", "step", "random", "auto", "screen"}


def url_path(path: str) -> str:
    """C:\\x\\y.jpg -> /C:/x/y.jpg: the form the gallery puts after "file://" (it was written for Linux paths)."""
    if not path:
        return ""
    p = str(path).replace("\\", "/")
    return "/" + p if len(p) > 1 and p[1] == ":" else p


def _packaged() -> bool:
    from .sandbox import is_packaged
    return is_packaged()


def _setting(key: str):
    return lambda backend: backend._settings[key]


def _library_case(path: str) -> str:
    """A library picture under its exact name: Windows may report it in another case, the gallery compares exactly."""
    try:
        folder, name = os.path.split(path)
        if os.path.normcase(folder) == os.path.normcase(wall.LIB):
            for f in os.listdir(wall.LIB):
                if f.lower() == name.lower():
                    return os.path.join(wall.LIB, f)
    except OSError:
        pass
    return path


class Backend(QObject):
    done = Signal(str, int, str, str)          # tag, exit code, output, why it failed
    wallpaperChanged = Signal(str)             # changed outside the gallery (Settings, the terminal, a schedule)
    toggleRequested = Signal()                 # the tray icon or the hotkey
    settingsRequested = Signal()
    notice = Signal(str)                       # one line for the gallery's toast
    animateChanged = Signal()
    themeChanged = Signal()
    clashChanged = Signal()
    settingsChanged = Signal()
    _finished = Signal(str, int, str, str, str)   # from a worker thread; Qt queues it to the GUI thread
    _spotlight = Signal()
    _found = Signal(str)

    def __init__(self, host=None, parent=None):
        super().__init__(parent)
        self.host = host                       # the App: the tray icon's place, the hotkey, start-up
        self._settings = wall.settings()
        self._pool = ThreadPoolExecutor(3, "wall")
        self._switcher = ThreadPoolExecutor(1, "switch")
        self._finished.connect(self._on_finished)
        self._found.connect(self.wallpaperChanged)
        self._spotlight.connect(lambda: self.notice.emit(
            "Windows Spotlight is off now: Settings › Personalization › Background turns it back on"))
        self._after_path = ""
        self._after = QTimer(self, singleShot=True, interval=1500, timeout=self._after_switch)
        self._accent, self._accent_text, self._dark, self._animate = QColor("#4cc2ff"), QColor("#000000"), True, True
        families = set(QFontDatabase.families())
        self._font = next((f for f in ("Segoe UI Variable Text", "Segoe UI") if f in families), "Segoe UI")
        self.last_focus_loss = 0.0
        self._target = -1
        self._clash = False                    # Windows picks an accent of its own, and Summit may not stop it
        self._auto_busy, self._auto_retry = False, 0.0
        # tools/render.py draws the gallery off-screen for checks and screenshots: no focus taken, ever
        self.quiet = False
        self.render_offset = QPoint(0, 0)
        self._schedule = QTimer(self, interval=60_000, timeout=self._maybe_change)
        self.refresh_theme()

    def start(self) -> None:
        """Called once the app is up: a "change at sign-in" schedule changes now, the others start counting."""
        self._schedule.start()
        self.watch_screens()
        QTimer.singleShot(4000, lambda: self._maybe_change(at_start=True))

    def shutdown(self) -> None:
        self._schedule.stop()
        self._pool.shutdown(wait=False, cancel_futures=True)
        self._switcher.shutdown(wait=False, cancel_futures=True)

    # ---- for Summit.Kit ----------------------------------------------------------------------------------------

    animate = Property(bool, lambda s: s._animate, notify=animateChanged)
    windowsAnimations = Property(bool, lambda s: platform_win.animations_on(), notify=animateChanged)
    accent = Property(QColor, lambda s: s._accent, notify=themeChanged)
    accentText = Property(QColor, lambda s: s._accent_text, notify=themeChanged)
    dark = Property(bool, lambda s: s._dark, notify=themeChanged)
    fontFamily = Property(str, lambda s: s._font, constant=True)

    @Slot()
    def refresh_theme(self) -> None:
        """Windows' accent and mode, again: after a colour change anywhere, or the app's own accent."""
        dark = platform_win.apps_dark()
        # the gallery is always dark glass, so it takes the shade Windows uses on dark surfaces, with black on it
        accent = QColor(platform_win.accent_palette()["light2"])
        if (dark, accent.name()) != (self._dark, self._accent.name()):
            self._dark, self._accent = dark, accent
            self.themeChanged.emit()
        clash = platform_win.accent_clash()
        if clash != self._clash:
            self._clash = clash
            self.clashChanged.emit()
            if not clash and self._settings["accent"]:   # just set to Manual in Windows' Settings: Summit's turn
                self.run(["accent", "now"], "accent")
        self.refresh_motion()

    def refresh_motion(self) -> None:
        motion = self._settings["animations"]
        on = platform_win.animations_on() if motion == "windows" else motion == "on"
        if on != self._animate:
            self._animate = on
        self.animateChanged.emit()             # also updates "Windows' own setting is …" in Settings

    # ---- for the gallery ---------------------------------------------------------------------------------------

    libraryPath = Property(str, lambda s: url_path(wall.LIB), constant=True)
    libraryFolder = Property(str, lambda s: wall.LIB, constant=True)
    thumbsUrl = Property(str, lambda s: QUrl.fromLocalFile(wall.THUMBS + os.sep).toString(), constant=True)
    nameFilters = Property("QVariantList", lambda s: ["*" + e for e in wall.EXTS], constant=True)
    version = Property(str, lambda s: VERSION, constant=True)
    homepage = Property(str, lambda s: HOMEPAGE, constant=True)
    installed = Property(bool, lambda s: bool(getattr(sys, "frozen", False)), constant=True)
    store = Property(bool, lambda s: _packaged(), constant=True)          # updated by the Microsoft Store
    offscreen = Property(bool, lambda s: s.quiet, constant=True)       # tools/render.py: windows open off-screen
    logoUrl = Property(str, lambda s: QUrl.fromLocalFile(str(icons.logo_path())).toString() if icons.logo_path()
                       else "", constant=True)

    @Slot("QVariantList", str)
    def run(self, argv, tag: str) -> None:
        """Run a wall command; done(tag, ...) answers. Switches run one at a time, in order."""
        argv = [str(a) for a in argv]
        ordered = tag in SWITCH_TAGS or tag.startswith(("get.", "getscreen."))
        (self._switcher if ordered else self._pool).submit(self._work, argv, tag)

    def _work(self, argv: list[str], tag: str) -> None:
        platform_win.com_init()
        lines, errors = [], []
        try:
            code = wall.run(argv, say=lines.append, background=False, complain=errors.append)
        except Exception as e:                # anything unforeseen still answers, so the gallery never hangs
            log.exception("wall %s", " ".join(argv))
            code, errors = 1, [str(e) or type(e).__name__]
        switched = next((x for x in reversed(lines) if isinstance(x, wall.Switched)), None)
        if switched is not None and switched.spotlight_was_on:
            self._spotlight.emit()
        out = "\n".join(url_path(_library_case(str(x))) if isinstance(x, wall.Switched) or (tag == "current" and x)
                        else str(x) for x in lines)
        self._finished.emit(tag, code, out, "; ".join(errors), str(switched) if switched and switched.main else "")

    @Slot(str, int, str, str, str)
    def _on_finished(self, tag, code, out, error, switched) -> None:
        if switched and code == 0:
            self._settings = wall.save_settings(lastChange=datetime.datetime.now().isoformat(timespec="seconds"))
            self._after_path = switched
            self._after.start()                # restarted by each quick switch: runs once, for the last
        if tag == "auto":
            self._auto_busy = False
            if code != 0:
                self._auto_retry = time.monotonic() + 15 * 60
        if tag == "accent" and code == 0:
            self.refresh_theme()
        self.done.emit(tag, code, out, error)

    def _after_switch(self) -> None:
        path = self._after_path

        def work():
            platform_win.com_init()
            wall.after_switch(path)
        self._pool.submit(work)

    def wallpaper_changed_elsewhere(self) -> None:
        """Windows says the wallpaper changed: tell the gallery, unless it was the gallery itself."""
        def work():
            platform_win.com_init()
            self._found.emit(url_path(_library_case(wall.current())))
        self._pool.submit(work)

    # ---- where the gallery goes -------------------------------------------------------------------------------

    @Slot(result="QVariantMap")
    def popupGeometry(self) -> dict:
        """The gallery's window and its slab of glass, in screen coordinates, beside the tray icon and above the
        taskbar (whichever edge that is), with room around the slab for its shadow but never over the taskbar."""
        tray = self.host.tray_rect() if self.host else QRect()
        icon = tray.center() if tray.isValid() and not tray.isEmpty() else None
        screen = (QGuiApplication.screenAt(icon) if icon is not None else None) or QGuiApplication.primaryScreen()
        g, w = screen.geometry(), screen.availableGeometry()
        gx, gy, gw, gh = g.x(), g.y(), g.width(), g.height()
        wx, wy, ww, wh = w.x(), w.y(), w.width(), w.height()
        if icon is None:                      # hidden in the overflow menu: where the notification area is
            icon = QPoint(wx + ww - 32, wy + wh + 24)
        if wy + wh < gy + gh:
            edge = "bottom"
        elif wy > gy:
            edge = "top"
        elif wx > gx:
            edge = "left"
        elif wx + ww < gx + gw:
            edge = "right"
        else:                                 # an auto-hiding taskbar takes no room: ask Windows where it is
            edge = ("left", "top", "right", "bottom")[platform_win.taskbar_edge()]
        gap, margin = 12, 44                  # Windows 11 keeps its own flyouts 12 px from the taskbar

        def clamp(v, lo, hi):
            return max(lo, min(hi, v))
        sw, sh = clamp(964, 160, ww - 2 * gap), clamp(664, 160, wh - 2 * gap)
        if edge in ("bottom", "top"):
            sx = clamp(icon.x() - sw // 2, wx + gap, wx + ww - gap - sw)
            sy = wy + wh - gap - sh if edge == "bottom" else wy + gap
        else:
            sy = clamp(icon.y() - sh // 2, wy + gap, wy + wh - gap - sh)
            sx = wx + gap if edge == "left" else wx + ww - gap - sw
        x0, y0 = max(wx, sx - margin), max(wy, sy - margin)
        x1, y1 = min(wx + ww, sx + sw + margin), min(wy + wh, sy + sh + margin)
        return {"x": x0 + self.render_offset.x(), "y": y0 + self.render_offset.y(), "width": x1 - x0,
                "height": y1 - y0, "slabX": sx - x0, "slabY": sy - y0,
                "slabW": sw, "slabH": sh, "iconX": icon.x() - x0, "iconY": icon.y() - y0, "screenX": gx - x0,
                "screenY": gy - y0, "screenW": gw, "screenH": gh, "edge": edge}

    @Slot(QObject)
    def prepareWindow(self, window) -> None:
        hwnd = int(window.winId())
        platform_win.square_corners(hwnd)
        platform_win.no_window_animation(hwnd)

    @Slot(QObject)
    def prepareSettingsWindow(self, window) -> None:
        platform_win.dark_title_bar(int(window.winId()), self._dark)

    @Slot(QObject)
    def activate(self, window) -> None:
        if self.quiet:
            return
        window.requestActivate()
        platform_win.bring_forward(int(window.winId()))

    galleryOpenChanged = Signal(bool)

    @Slot(bool)
    def noteGalleryOpen(self, open_: bool) -> None:
        """The tray icon fills while the gallery is open."""
        log.info("gallery %s", "opens" if open_ else "closes")
        self.galleryOpenChanged.emit(open_)

    @Slot(str)
    def trace(self, text: str) -> None:
        log.info("%s", text)

    @Slot()
    def noteFocusLost(self) -> None:
        """The gallery closed because something else took the focus: a click on the tray icon just now did
        that, and must not open it again."""
        self.last_focus_loss = time.monotonic()

    # ---- settings ----------------------------------------------------------------------------------------------

    galleryStyle = Property(int, lambda s: int(s._settings["galleryStyle"]), notify=settingsChanged)
    accentFromWallpaper = Property(bool, lambda s: bool(s._settings["accent"]), notify=settingsChanged)
    lockScreen = Property(bool, lambda s: bool(s._settings["lockScreen"]), notify=settingsChanged)
    hotkey = Property(str, _setting("hotkey"), notify=settingsChanged)
    hotkeyWorks = Property(bool, lambda s: bool(s.host and s.host.hotkey_works()), notify=settingsChanged)
    motion = Property(str, _setting("animations"), notify=settingsChanged)
    eachScreen = Property(bool, lambda s: bool(s._settings["eachScreen"]), notify=settingsChanged)
    changeEvery = Property(str, _setting("changeEvery"), notify=settingsChanged)
    changeFrom = Property(str, _setting("changeFrom"), notify=settingsChanged)
    autoUpdate = Property(bool, lambda s: bool(s._settings["autoUpdate"]), notify=settingsChanged)
    startAtLogin = Property(bool, lambda s: bool(s.host and s.host.starts_at_login()), notify=settingsChanged)
    fullQuality = Property(bool, lambda s: bool(s._settings["fullQuality"]), notify=settingsChanged)
    canSetAccent = Property(bool, lambda s: platform_win.can_set_accent(), constant=True)
    accentClash = Property(bool, lambda s: s._clash, notify=clashChanged)

    def _save(self, **changes) -> None:
        self._settings = wall.save_settings(**changes)
        self.settingsChanged.emit()

    def reload_settings(self) -> None:
        """Someone else (the app, `wall` in a terminal) saved settings: show them."""
        self._settings = wall.settings()
        self.settingsChanged.emit()

    @Slot(int)
    def setGalleryStyle(self, style: int) -> None:
        self._save(galleryStyle=max(0, min(2, int(style))))

    @Slot(bool)
    def setAccentFromWallpaper(self, on: bool) -> None:
        self._save(accent=bool(on))            # `wall accent` saves it too; set here so the switch moves at once
        self.run(["accent", "on" if on else "off"], "accent")

    @Slot(bool)
    def setLockScreen(self, on: bool) -> None:
        self._save(lockScreen=bool(on))
        if on:
            self.run(["lock", "on"], "lock")

    @Slot(str)
    def setHotkey(self, combo: str) -> None:
        self._save(hotkey=combo, hotkeyChosen=True)
        if self.host:
            self.host.apply_hotkey()
        self.settingsChanged.emit()

    @Slot(str)
    def setMotion(self, motion: str) -> None:
        self._save(animations=motion if motion in ("windows", "on", "off") else "on")
        self.refresh_motion()

    @Slot(str)
    def setChangeEvery(self, every: str) -> None:
        self._save(changeEvery=every if every in ("never", "hour", "day", "login") else "never")

    @Slot(str)
    def setChangeFrom(self, source: str) -> None:
        self._save(changeFrom=source if source in ("library", "discover") else "library")

    @Slot(bool)
    def setEachScreen(self, on: bool) -> None:
        self._save(eachScreen=bool(on))

    # ---- screens: where a click in the gallery puts the picture -------------------------------------------------

    screensChanged = Signal()
    targetChanged = Signal()
    screenCount = Property(int, lambda s: len(QGuiApplication.screens()), notify=screensChanged)
    targetScreen = Property(int, lambda s: s._target, notify=targetChanged)   # -1: every screen

    @Slot(int)
    def setTargetScreen(self, screen: int) -> None:
        self._target = screen if 0 <= screen < len(QGuiApplication.screens()) else -1
        self.targetChanged.emit()

    def watch_screens(self) -> None:
        app = QGuiApplication.instance()
        def changed(*_):
            if self._target >= len(QGuiApplication.screens()):
                self.setTargetScreen(-1)
            self.screensChanged.emit()
        app.screenAdded.connect(changed)
        app.screenRemoved.connect(changed)

    @Slot(bool)
    def setAutoUpdate(self, on: bool) -> None:
        self._save(autoUpdate=bool(on))

    @Slot(bool)
    def setStartAtLogin(self, on: bool) -> None:
        if self.host:
            self.host.set_start_at_login(on)
        self.settingsChanged.emit()

    @Slot(bool)
    def setFullQuality(self, on: bool) -> None:
        self._save(fullQuality=bool(on))
        path = wall.current()
        if path:                               # it takes effect when a picture is set: set this one again
            self.run(["set", path], "set")

    @Slot()
    def openSettings(self) -> None:
        self.settingsRequested.emit()

    @Slot()
    def openLibraryFolder(self) -> None:
        os.makedirs(wall.LIB, exist_ok=True)
        os.startfile(wall.LIB)

    @Slot(str)
    def openUrl(self, url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))

    @Slot(str)
    def openWindowsSettings(self, page: str) -> None:
        """A page of Windows' own Settings, e.g. "easeofaccess-visualeffects" for Animation effects."""
        os.startfile(f"ms-settings:{page}")

    # ---- Change automatically ----------------------------------------------------------------------------------

    def _maybe_change(self, at_start: bool = False) -> None:
        every = self._settings["changeEvery"]
        if every == "never" or self._auto_busy or time.monotonic() < self._auto_retry:
            return
        if self.host and self.host.gallery_open():
            return                             # never under the user's hands
        try:
            last = datetime.datetime.fromisoformat(self._settings.get("lastChange") or "")
        except ValueError:
            last = None
        now = datetime.datetime.now()
        due = ((every == "login" and at_start)
               or (every == "hour" and (last is None or (now - last).total_seconds() >= 3600))
               or (every == "day" and (last is None or last.date() < now.date())))
        if due:
            self._auto_busy = True
            if self._settings["changeFrom"] == "discover":
                self.run(["daily"], "auto")
            else:
                self.run(["random", "--each-screen"] if self._settings["eachScreen"] else ["random"], "auto")
