"""Summit Wallpapers for Windows: the tray icon, and everything that runs while it is there.

    click the icon ............ the gallery, beside it
    scroll on the icon ........ the next or previous wallpaper, without opening anything
    middle-click the icon ..... a random one
    Win+Alt+W ................. the gallery (another shortcut, or none, in Settings)
    right-click ............... the gallery, a random wallpaper, the library folder, Settings, Quit

Started again (from the Start menu, say) it opens the gallery of the copy already running. --background (used
when it starts with Windows) shows nothing; --gallery and --settings open those at once.
"""
from __future__ import annotations

import hashlib
import logging
import logging.handlers
import os
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl, QtMsgType, qInstallMessageHandler
from PySide6.QtGui import QAction, QCursor, QFont
from PySide6.QtNetwork import QLocalServer, QLocalSocket, QNetworkAccessManager, QNetworkProxyFactory, QNetworkRequest
from PySide6.QtQml import QQmlApplicationEngine, QQmlNetworkAccessManagerFactory, qmlRegisterSingletonInstance
from PySide6.QtQuick import QQuickWindow
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import icons, package, platform_win, wall
from .backend import Backend
from .version import USER_AGENT, VERSION

APP_NAME = "Summit Wallpapers"
APP_ID = "VicegerentPrince.SummitWallpapers"
HERE = Path(__file__).resolve().parent
# a built copy (the Store package): the QML is staged beside the code, and BUILD marks it
FROZEN = getattr(sys, "frozen", False) or (HERE / "BUILD").exists()
PACKAGED = package.is_packaged()
SERVER = "SummitWallpapers-" + hashlib.sha1(os.environ.get("USERNAME", "").encode()).hexdigest()[:10]
HOTKEY_ID = 0x5357
TIP = "Summit Wallpapers\nClick for the gallery · scroll to change · middle-click for a random one"

log = logging.getLogger("summit")

MODIFIERS = {"Win": platform_win.MOD_WIN, "Ctrl": platform_win.MOD_CONTROL, "Alt": platform_win.MOD_ALT,
             "Shift": platform_win.MOD_SHIFT}
# Tried in turn until one is free, while you have not chosen a shortcut yourself. Win+Alt+W and Win+Shift+W
# were taken on the first PC this ran on; no Ctrl+Alt ones, which are AltGr on many European keyboards.
HOTKEYS = ("Win+Ctrl+W", "Win+Alt+P", "Win+Alt+S", "Win+Ctrl+Shift+W")
KEYS = {**{chr(c): c for c in range(0x41, 0x5B)}, **{str(d): 0x30 + d for d in range(10)},
        **{f"F{n}": 0x6F + n for n in range(1, 13)}, "Space": 0x20}


def parse_hotkey(text: str) -> tuple[int, int]:
    """"Win+Alt+W" -> (modifiers, virtual key); (0, 0) for "Off" or anything unreadable."""
    mods, key = 0, 0
    for part in (p.strip() for p in str(text).split("+")):
        if part in MODIFIERS:
            mods |= MODIFIERS[part]
        elif part.upper() in KEYS:
            key = KEYS[part.upper()]
        elif part in KEYS:
            key = KEYS[part]
    return (mods, key) if mods and key else (0, 0)


def qml_dir() -> Path:
    if FROZEN:
        return HERE / "qml"                       # staged by the build
    sys.path.insert(0, str(HERE.parent))          # windows/assemble.py, beside the package
    import assemble
    return assemble.stage(HERE.parent / "build" / "qml")


def setup_logging() -> None:
    logs = os.path.join(wall.LOCAL, "Logs")
    os.makedirs(logs, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(os.path.join(logs, "summit-wallpapers.log"),
                                                   maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    if sys.stderr is not None:                     # pythonw has no console
        root.addHandler(logging.StreamHandler())
    sys.excepthook = lambda kind, value, tb: log.critical("unhandled", exc_info=(kind, value, tb))
    threading.excepthook = lambda a: log.critical("unhandled in %s", a.thread, exc_info=(a.exc_type, a.exc_value, a.exc_traceback))
    levels = {QtMsgType.QtDebugMsg: logging.DEBUG, QtMsgType.QtInfoMsg: logging.INFO,
              QtMsgType.QtWarningMsg: logging.WARNING, QtMsgType.QtCriticalMsg: logging.ERROR,
              QtMsgType.QtFatalMsg: logging.CRITICAL}
    qInstallMessageHandler(lambda kind, context, text: logging.getLogger("qt").log(levels.get(kind, logging.INFO), text))


class _AgentNetwork(QNetworkAccessManager):
    """The gallery's network requests say who is asking, as `wall` does: Wallhaven sees Summit, not "Qt"."""

    def createRequest(self, operation, request, data=None):
        if not request.hasRawHeader("User-Agent"):
            request = QNetworkRequest(request)
            request.setHeader(QNetworkRequest.UserAgentHeader, USER_AGENT)
        return super().createRequest(operation, request, data)


class _AgentNetworkFactory(QQmlNetworkAccessManagerFactory):
    def create(self, parent):
        return _AgentNetwork(parent)


def send_to_running(message: str) -> bool:
    """Hand MESSAGE to the copy already running; False when there is none."""
    socket = QLocalSocket()
    socket.connectToServer(SERVER)
    if not socket.waitForConnected(400):
        return False
    socket.write(message.encode())
    socket.flush()
    socket.waitForBytesWritten(400)
    socket.disconnectFromServer()
    return True


class App(QObject):
    def __init__(self, args: list[str]):
        super().__init__()
        self.backend = Backend(host=self)
        qmlRegisterSingletonInstance(Backend, "Summit.Native", 1, 0, "Backend", self.backend)
        self.engine = QQmlApplicationEngine()
        self._network = _AgentNetworkFactory()
        self.engine.setNetworkAccessManagerFactory(self._network)
        qml = qml_dir()
        self.engine.addImportPath(str(qml))
        self.engine.warnings.connect(lambda ws: [log.warning("QML: %s", w.toString()) for w in ws])
        self.engine.load(QUrl.fromLocalFile(str(qml / "Main.qml")))
        if not self.engine.rootObjects():
            raise RuntimeError(f"the gallery did not load; see the log in {os.path.join(wall.LOCAL, 'Logs')}")
        self.root = self.engine.rootObjects()[0]

        self._gallery_open = False
        self._dark_taskbar = platform_win.taskbar_dark()
        self.tray = QSystemTrayIcon(self)
        self.tray.setToolTip(TIP)
        self.tray.setIcon(icons.tray_icon(self._dark_taskbar))
        self.tray.activated.connect(self._on_tray)
        self.tray.setContextMenu(self._menu())
        self.tray.show()
        self.backend.galleryOpenChanged.connect(self._on_gallery_open)

        self.messages = platform_win.MessageWindow(self._on_message)
        self._hotkey_ok = False
        self.apply_hotkey()
        self._wheel, self._wheel_quiet_until = 0, 0.0
        self._rect, self._rect_until = None, 0.0
        self._hover = QTimer(self, interval=250, timeout=self._watch_hover)
        self._hover.start()

        self.server = QLocalServer(self)
        QLocalServer.removeServer(SERVER)
        self.server.listen(SERVER)
        self.server.newConnection.connect(self._on_connection)

        self.backend.start()
        if wall.settings()["firstRun"]:
            QTimer.singleShot(2500, self._first_run)
        if "--settings" in args:
            QTimer.singleShot(300, self.backend.openSettings)
        elif "--gallery" in args:
            QTimer.singleShot(300, lambda: self.show_gallery(True))
        log.info("Summit Wallpapers %s started (%s)", VERSION, "installed" if FROZEN else "from source")

    # ---- the menu and the icon ----------------------------------------------------------------------------------

    def _menu(self) -> QMenu:
        menu = QMenu()
        gallery = QAction("Open the gallery", menu, triggered=lambda: self.show_gallery(True))
        font = gallery.font()
        font.setBold(True)
        gallery.setFont(font)
        menu.addAction(gallery)
        menu.addAction(QAction("Random wallpaper", menu, triggered=lambda: self.backend.run(["random"], "random")))
        menu.addAction(QAction("Next wallpaper", menu, triggered=lambda: self.backend.run(["next"], "step")))
        menu.addSeparator()
        # about the wallpaper on the desktop; their labels are set each time the menu opens
        self._favourite = QAction("Favourite this wallpaper", menu, checkable=True, triggered=self._toggle_favourite)
        self._hide = QAction("Never show this again", menu, triggered=self._hide_current)
        self._credit = QAction("Who took this photo?", menu, triggered=self._open_credit)
        for action in (self._favourite, self._hide, self._credit):
            menu.addAction(action)
        menu.aboutToShow.connect(self._refresh_menu)
        menu.addSeparator()
        menu.addAction(QAction("Open the Wallpapers folder", menu, triggered=self.backend.openLibraryFolder))
        menu.addAction(QAction("Settings…", menu, triggered=self.backend.openSettings))
        menu.addSeparator()
        menu.addAction(QAction("Quit Summit Wallpapers", menu, triggered=QApplication.quit))
        self._menu_ref = menu
        return menu

    def _refresh_menu(self) -> None:
        self._menu_path = wall.current()
        in_library = bool(self._menu_path) and os.path.normcase(os.path.dirname(self._menu_path)) == os.path.normcase(wall.LIB)
        self._favourite.setEnabled(in_library)
        self._favourite.setChecked(wall.is_marked(self._menu_path, "favourites"))
        self._hide.setEnabled(in_library)
        self._credit.setEnabled(bool(wall.wallhaven_page(self._menu_path)))

    def _toggle_favourite(self, on: bool) -> None:
        self.backend.run(["fav", "on" if on else "off", self._menu_path], "mark")

    def _hide_current(self) -> None:
        """Never again in a shuffle, and away from the desktop now."""
        self.backend.run(["hide", self._menu_path], "mark")
        self.backend.run(["random"], "random")

    def _open_credit(self) -> None:
        self.backend.openUrl(wall.wallhaven_page(self._menu_path))

    def _on_tray(self, reason) -> None:
        log.info("tray: %s (gallery open: %s, focus lost %.2f s ago)", reason, self._gallery_open,
                 time.monotonic() - self.backend.last_focus_loss)
        if reason == QSystemTrayIcon.Trigger:
            # a click on the icon while the gallery is open first takes the focus from it, which closes it:
            # that click must not open it again
            if time.monotonic() - self.backend.last_focus_loss < 0.5:
                return
            self.show_gallery(not self._gallery_open)
        elif reason == QSystemTrayIcon.MiddleClick:
            self.backend.run(["random"], "random")

    def show_gallery(self, open_: bool) -> None:
        self.root.setProperty("open", open_)

    def _on_gallery_open(self, open_: bool) -> None:
        self._gallery_open = open_
        self.tray.setIcon(icons.tray_icon(self._dark_taskbar, open_))

    # ---- messages from Windows ---------------------------------------------------------------------------------

    def _on_message(self, msg, wparam, lparam):
        if msg == platform_win.WM_SETTINGCHANGE:
            section = platform_win.setting_name(lparam)
            if wparam == platform_win.SPI_SETDESKWALLPAPER:
                self.backend.wallpaper_changed_elsewhere()
            elif wparam == platform_win.SPI_SETCLIENTAREAANIMATION:
                self.backend.refresh_motion()
            if section == "ImmersiveColorSet":
                self.backend.refresh_theme()
                dark = platform_win.taskbar_dark()
                if dark != self._dark_taskbar:
                    self._dark_taskbar = dark
                    self.tray.setIcon(icons.tray_icon(dark, self._gallery_open))
        elif msg == platform_win.WM_HOTKEY and wparam == HOTKEY_ID:
            self.show_gallery(not self._gallery_open)
        elif msg == platform_win.WM_INPUT:
            turn = self.messages.wheel(lparam)
            if turn:
                self._on_wheel(turn)
        return None

    def _watch_hover(self) -> None:
        # the icon's place, asked from Windows every 3 s; the pointer is the only thing read 10 times a second
        now = time.monotonic()
        if now >= self._rect_until:
            self._rect, self._rect_until = self.tray.geometry(), now + 3
        rect = self._rect
        inside = rect.isValid() and not rect.isEmpty() and rect.adjusted(-2, -2, 2, 2).contains(QCursor.pos())
        self.messages.watch_mouse(inside)
        if not inside:
            self._wheel = 0

    def _on_wheel(self, turn: int) -> None:
        """Scrolling on the tray icon steps through the library: one notch, one picture, at most 4 a second."""
        self._wheel += turn
        if abs(self._wheel) < 120 or time.monotonic() < self._wheel_quiet_until:
            return
        self.backend.run(["prev" if self._wheel > 0 else "next"], "step")
        self._wheel, self._wheel_quiet_until = 0, time.monotonic() + 0.25

    def _on_connection(self) -> None:
        socket = self.server.nextPendingConnection()
        socket.waitForReadyRead(400)
        message = bytes(socket.readAll()).decode(errors="replace").strip()
        if message == "settings":
            self.backend.openSettings()
        elif message == "gallery":
            self.show_gallery(True)

    # ---- for the backend: the icon's place, the hotkey, start-up ---------------------------------------------

    def tray_rect(self):
        return self.tray.geometry()

    def gallery_open(self) -> bool:
        return self._gallery_open

    def apply_hotkey(self) -> None:
        s = wall.settings()
        mods, key = parse_hotkey(s["hotkey"])
        if not key:                            # "Off"
            self.messages.drop_hotkey(HOTKEY_ID)
            self._hotkey_ok = True
            return
        self._hotkey_ok = self.messages.hotkey(HOTKEY_ID, mods, key)
        if self._hotkey_ok:
            return
        log.warning("the shortcut %s is taken by another app", s["hotkey"])
        if s["hotkeyChosen"]:                  # yours: Settings says it is taken; it is not changed for you
            return
        for combo in HOTKEYS:
            if combo != s["hotkey"] and self.messages.hotkey(HOTKEY_ID, *parse_hotkey(combo)):
                wall.save_settings(hotkey=combo)
                self.backend.reload_settings()
                self._hotkey_ok = True
                log.info("the gallery's shortcut is %s", combo)
                return

    def hotkey_works(self) -> bool:
        return self._hotkey_ok

    def start_command(self) -> str:
        if getattr(sys, "frozen", False):
            return f'"{sys.executable}" --background'
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        return f'"{pythonw}" "{HERE.parent / "summit-wallpapers.pyw"}" --background'

    def starts_at_login(self) -> bool:
        if PACKAGED:
            return package.startup_enabled()
        return platform_win.starts_at_login(APP_NAME)

    def set_start_at_login(self, on: bool) -> None:
        if PACKAGED:                           # the package's startup task; a Run entry would not take
            package.set_startup(on)
        else:
            platform_win.set_start_at_login(APP_NAME, self.start_command() if on else None)

    def _first_run(self) -> None:
        """Once: the icon goes on the taskbar (not into the hidden-icons menu), Summit starts with Windows from
        now on, and a notification says where everything is."""
        if not PACKAGED:
            process = getattr(sys, "_base_executable", sys.executable) if not FROZEN else sys.executable
            platform_win.promote_tray_icon(process, APP_NAME)
        self.set_start_at_login(True)
        starter = not wall.library()
        if starter:                               # nothing to look at yet: 12 top-rated 4K photos to start with
            self.backend.run(["fetch", "-n", "12"], "starter")
        wall.save_settings(firstRun=False)
        self.backend.settingsChanged.emit()
        self.tray.showMessage("Summit Wallpapers is in your notification area",
                              "Click the mountain for the gallery, scroll on it to change the wallpaper, "
                              "right-click for Settings." + (" 12 photos to start with are on their way."
                                                             if starter else ""), icons.app_icon(), 9000)

    def close(self) -> None:
        self._hover.stop()
        self.messages.close()
        self.backend.shutdown()
        self.tray.hide()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    if PACKAGED:
        # from the Start menu: the gallery; from the startup task at sign-in: just the tray icon
        argv.append("--background" if package.started_at_sign_in() else "--gallery")
    else:
        platform_win.set_app_id(APP_ID)        # a packaged app has its own identity already
    QQuickStyle.setStyle("FluentWinUI3")
    app = QApplication(argv)
    # already running: a start from the Start menu opens its gallery; a start with Windows does nothing
    if send_to_running("settings" if "--settings" in argv else "nothing" if "--background" in argv else "gallery"):
        return 0
    setup_logging()
    wall.migrate()
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(VERSION)
    app.setOrganizationName("Summit")
    app.setWindowIcon(icons.app_icon())
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("windows11")                 # Windows 11's own menus; Qt keeps its default if it is missing
    font = app.font()
    font.setStyleStrategy(QFont.NoSubpixelAntialias)   # grey anti-aliasing: colour fringes show on glass
    app.setFont(font)
    QNetworkProxyFactory.setUseSystemConfiguration(True)
    try:
        summit = App(argv)
    except Exception:
        log.exception("could not start")
        return 1
    app.aboutToQuit.connect(summit.close)
    return app.exec()
