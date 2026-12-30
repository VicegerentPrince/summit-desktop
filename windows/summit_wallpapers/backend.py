"""What the gallery asks of Windows and of `wall`: the QML singleton Summit.Native.Backend.

On Plasma, the gallery runs `wall` as a separate command and reads Plasma's theme and settings. Here one object
does all of that for it:
  - runs wall commands on worker threads (switches in order on one of them, everything else on a small pool)
    and answers with done(tag, code, output, error), the same tags the Plasma widget's main.qml uses;
  - the lock screen and accent follow 1.5 s after the last of several quick switches, not after each one;
  - Windows' accent colour, dark mode and "Animation effects" setting, live;
  - where the gallery goes: beside the tray icon or the button, above the taskbar, on whichever screen and edge it is;
  - the button on the taskbar: the offer, Windows' question and its answer;
  - the settings the Settings window shows, and "Change automatically".
"""
from __future__ import annotations

import datetime
import logging
import math
import os
import stat
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import Property, QObject, QPoint, QRect, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QDesktopServices, QFontDatabase, QGuiApplication

from . import icons, platform_win, taskbar, wall
from .version import HOMEPAGE, VERSION

log = logging.getLogger("summit.backend")
SWITCH_TAGS = {"set", "step", "random", "auto", "screen"}


def url_path(path: str) -> str:
    """C:\\x\\y.jpg -> /C:/x/y.jpg: the form the gallery puts after "file://" (it was written for Linux paths). The
    drive is always a capital, as in Main.qml's urlPath: the gallery compares exactly."""
    if not path:
        return ""
    p = str(path).replace("\\", "/")
    return "/" + p[0].upper() + p[1:] if len(p) > 1 and p[1] == ":" else p


def _folder_url(path: str) -> str:
    return QUrl.fromLocalFile(path).toString(QUrl.FullyEncoded)


def _model_url(path: str) -> str:
    """A folder as Qt's folder model wants it: it decodes the address twice, and a # in a name would end it."""
    return _folder_url(path.replace("%", "%25").replace("#", "%23"))


def _folder_id(path: str) -> str:
    """"" while there is no such folder; something else again when it is deleted and made anew."""
    try:
        s = os.stat(path)
    except OSError:
        return ""
    return f"{s.st_dev}:{s.st_ino}" if stat.S_ISDIR(s.st_mode) else ""


def _on_screen(x: int, y: int) -> tuple:
    """The screen a point in real pixels is on, and that point in Qt's own coordinates: those start where the screen's
    real ones do, and are scaled from there."""
    for screen in QGuiApplication.screens():
        g, scale = screen.geometry(), screen.devicePixelRatio()
        if g.x() <= x < g.x() + g.width() * scale and g.y() <= y < g.y() + g.height() * scale:
            return screen, QPoint(g.x() + round((x - g.x()) / scale), g.y() + round((y - g.y()) / scale))
    return QGuiApplication.primaryScreen(), None


def gallery_place(screen: QRect, work: QRect, icon: QPoint | None, bar_edge: str, hidden_bar: int = 0) -> dict:
    """The gallery's window and its slab of glass, beside the tray icon (None: hidden in the overflow menu) and clear of
    the taskbar, with room around the slab for its shadow but never over the taskbar.

    WORK is the part of SCREEN Windows leaves to apps. A taskbar that hides itself takes none of it, and comes up over
    whatever is there: HIDDEN_BAR is how thick it is, and the gallery keeps clear of it all the same, as Start does."""
    g, w = QRect(screen), QRect(work)
    if hidden_bar:
        edge = bar_edge
        if edge == "bottom":
            w.setBottom(min(w.bottom(), g.bottom() - hidden_bar))
        elif edge == "top":
            w.setTop(max(w.top(), g.top() + hidden_bar))
        elif edge == "left":
            w.setLeft(max(w.left(), g.left() + hidden_bar))
        else:
            w.setRight(min(w.right(), g.right() - hidden_bar))
    elif w.bottom() < g.bottom():
        edge = "bottom"
    elif w.top() > g.top():
        edge = "top"
    elif w.left() > g.left():
        edge = "left"
    elif w.right() < g.right():
        edge = "right"
    else:                                     # no taskbar on this screen
        edge = bar_edge
    wx, wy, ww, wh = w.x(), w.y(), w.width(), w.height()
    if icon is None:                          # where the notification area is
        icon = QPoint(wx + ww - 32, wy + wh + 24)
    gap, margin = 12, 44                      # Windows 11 keeps its own flyouts 12 px from the taskbar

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
    return {"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0, "slabX": sx - x0, "slabY": sy - y0,
            "slabW": sw, "slabH": sh, "iconX": icon.x() - x0, "iconY": icon.y() - y0, "screenX": g.x() - x0,
            "screenY": g.y() - y0, "screenW": g.width(), "screenH": g.height(), "edge": edge}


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
    foldersChanged = Signal()
    settingsChanged = Signal()
    _finished = Signal(str, int, str, str, str)   # from a worker thread; Qt queues it to the GUI thread
    _looked = Signal(str, str)
    _taskbar_seen = Signal(bool, bool)
    _spotlight = Signal()
    _found = Signal(str)

    def __init__(self, host=None, parent=None):
        super().__init__(parent)
        self.host = host                       # the App: the tray icon's place, the hotkey, start-up
        self._settings = wall.settings()
        self._pool = ThreadPoolExecutor(3, "wall")
        self._switcher = ThreadPoolExecutor(1, "switch")
        self._finished.connect(self._on_finished)
        self._looked.connect(self._on_looked)
        self._taskbar_seen.connect(self._on_taskbar_seen)
        self._found.connect(self.wallpaperChanged)
        self._spotlight.connect(lambda: self.notice.emit(
            "Windows Spotlight is off now: Settings › Personalization › Background turns it back on"))
        self._after_path = ""
        self._after = QTimer(self, singleShot=True, interval=1500, timeout=self._after_switch)
        self._accent, self._accent_text, self._dark, self._animate = QColor("#4cc2ff"), QColor("#000000"), True, True
        families = set(QFontDatabase.families())
        self._font = next((f for f in ("Segoe UI Variable Text", "Segoe UI") if f in families), "Segoe UI")
        self.last_focus_loss, self.focus_lost_at = 0.0, (0, 0)
        self._target = -1
        self._clash = False                    # Windows picks an accent of its own, and Summit may not stop it
        self._folders = (_folder_id(wall.LIB), _folder_id(wall.THUMBS))
        self._may_pin = self._pinned = False   # until Windows has been asked (look_at_taskbar)
        self._question, self._asked_at, self._in_doubt_until = None, 0.0, 0.0
        self._listen = QTimer(self, interval=200, timeout=self._hear)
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
        self.look_at_taskbar()
        QTimer.singleShot(4000, lambda: self._maybe_change(at_start=True))

    def shutdown(self) -> None:
        self._schedule.stop()
        self._listen.stop()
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
    libraryUrl = Property(str, lambda s: _folder_url(wall.LIB), constant=True)
    # for Qt's folder models: a folder of Summit's that holds no pictures, and the two they show once they are there
    ownFolder = Property(str, lambda s: _folder_url(wall.LOCAL), constant=True)
    libraryModel = Property(str, lambda s: _model_url(wall.LIB) if s._folders[0] else s.ownFolder,
                            notify=foldersChanged)
    thumbsModel = Property(str, lambda s: _model_url(wall.THUMBS) if s._folders[1] else s.ownFolder,
                           notify=foldersChanged)

    def _look(self) -> None:
        """Are the folders there? After every command (each opening of the gallery runs two), and on their thread:
        Pictures can be on a network drive that takes its time to answer."""
        self._looked.emit(_folder_id(wall.LIB), _folder_id(wall.THUMBS))

    @Slot(str, str)
    def _on_looked(self, library: str, thumbs: str) -> None:
        """Qt's folder model does not notice a folder made after it looked, nor one deleted and made again."""
        if (library, thumbs) != self._folders:
            self._folders = ("", "")           # let go of them first: a folder made again has the same name
            self.foldersChanged.emit()
            self._folders = (library, thumbs)
            self.foldersChanged.emit()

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
        self._look()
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
        """Where the gallery opens now, in screen coordinates (see gallery_place)."""
        edge, thickness, hides = platform_win.taskbar()
        screen = QGuiApplication.primaryScreen()
        clicked = self.host.clicked_button() if self.host else None
        if clicked:                           # the button on the taskbar
            screen, icon = _on_screen(*clicked)
        else:
            tray = self.host.tray_rect() if self.host else QRect()
            icon = tray.center() if tray.isValid() and not tray.isEmpty() else None
            if icon is not None and not hides:    # a hidden taskbar takes the icon along, off the main screen's edge
                screen = QGuiApplication.screenAt(icon) or screen
        hidden_bar = math.ceil(thickness / screen.devicePixelRatio()) if hides else 0
        geo = gallery_place(screen.geometry(), screen.availableGeometry(), icon,
                            ("left", "top", "right", "bottom")[edge], hidden_bar)
        geo["x"] += self.render_offset.x()
        geo["y"] += self.render_offset.y()
        return geo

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

    @Slot(bool, int)
    def noteGalleryOpen(self, open_: bool, pictures: int) -> None:
        """The tray icon fills while the gallery is open."""
        if open_:
            log.info("gallery opens (%d pictures in the library)", pictures)
        else:
            log.info("gallery closes")
        self.galleryOpenChanged.emit(open_)

    @Slot(str)
    def trace(self, text: str) -> None:
        log.info("%s", text)

    @Slot(result=bool)
    def isDoubleClick(self) -> bool:
        """Is the gallery losing the focus to the second half of the double click that opened it?"""
        return bool(self.host and self.host.second_click())

    @Slot()
    def noteFocusLost(self) -> None:
        """The gallery closed because something else took the focus: a click on the tray icon or on the button just now
        did that, and must not open it again."""
        self.last_focus_loss, self.focus_lost_at = time.monotonic(), platform_win.pointer()

    # ---- a button on the taskbar (see taskbar.py) --------------------------------------------------------------

    taskbarChanged = Signal()
    pinAnswered = Signal(bool)
    canPin = Property(bool, lambda s: s._may_pin, notify=taskbarChanged)
    pinned = Property(bool, lambda s: s._pinned, notify=taskbarChanged)
    askingToPin = Property(bool, lambda s: s._question is not None, notify=taskbarChanged)
    offerPin = Property(bool, lambda s: s._may_pin and not s._pinned and bool(s._settings["offerPin"]),
                        notify=taskbarChanged)

    @Slot()
    def look_at_taskbar(self) -> None:
        """Is the button there, and may Summit ask for it? You can put it there and take it away without Summit."""
        if _packaged():
            self._pool.submit(lambda: self._taskbar_seen.emit(taskbar.may_ask(), taskbar.pinned()))

    @Slot(bool, bool)
    def _on_taskbar_seen(self, may_ask: bool, pinned: bool) -> None:
        if pinned and not self._pinned and time.monotonic() < self._in_doubt_until:
            self._answered(True)
        elif (may_ask, pinned) != (self._may_pin, self._pinned):
            self._may_pin, self._pinned = may_ask, pinned
            self.taskbarChanged.emit()

    @Slot()
    def pin(self) -> None:
        """Have Windows ask the user. The answer comes in its own time: 0.2 s after it is given, _hear has it."""
        if self._question is not None:
            return
        try:
            self._question, self._asked_at = taskbar.Question(), time.monotonic()
        except OSError as e:
            log.info("Windows does not ask about the taskbar: %s", e)
            self._answered(False, asked=False)
            return
        log.info("Windows asks about the taskbar")
        self.taskbarChanged.emit()
        self._listen.start(200)

    def _hear(self) -> None:
        now = time.monotonic()
        if self._question is None:             # half a minute of doubt after a no, see below
            if now < self._in_doubt_until:
                self.look_at_taskbar()
            else:
                self._listen.stop()
            return
        answer, waited = self._question.answer(), now - self._asked_at
        if answer is None and waited < 600:    # the question stays on the screen until it is answered or put away
            self._listen.setInterval(200 if waited < 30 else 2000)
            return
        self._question.close()
        self._question = None
        if answer:
            self._answered(True)
            return
        # When an earlier question of Summit's is still on the screen, Windows says no to the second one at once, and a
        # Yes to either puts the button there. What counts is the taskbar, so that is looked at for a while.
        self._in_doubt_until = now + 30
        self._listen.setInterval(1000)
        # a no within half a second is not the user's: Windows did not even ask (notifications are off, say)
        self._answered(False, asked=waited > 0.5)

    def _answered(self, yes: bool, asked: bool = True) -> None:
        log.info("the taskbar: %s", "yes" if yes else "no" if asked else "Windows did not ask")
        self._pinned = self._pinned or yes
        self._save(offerPin=False)             # answered: from now on it is in Settings only
        self.taskbarChanged.emit()
        if yes:
            self._listen.stop()
            self._in_doubt_until = 0.0
            self.notice.emit("There it is. Scroll on it to change the wallpaper")
        elif not asked:
            self.notice.emit("To pin it yourself, right-click Summit in Start")
        self.pinAnswered.emit(yes)

    @Slot()
    def dropPinOffer(self) -> None:
        self._save(offerPin=False)
        self.taskbarChanged.emit()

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
    alphaCodersKey = Property(str, _setting("alphaCodersKey"), notify=settingsChanged)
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

    @Slot(str)
    def setAlphaCodersKey(self, key: str) -> None:
        self._save(alphaCodersKey=key.strip())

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
