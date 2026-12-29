"""Draw the gallery the way the app does, off-screen, and save pictures of it.

    uv run python tools/render.py OUT_DIR [--styles 1,0,2] [--tabs 0,1] [--wait 6]

The app's own QML and Backend, opened with no focus taken and the window parked far outside every screen, so
nothing appears or moves on the desktop while it runs. Used to check the gallery after a change, and to make
the README's screenshots. Each picture is the slab alone (style-tab.png), cropped from the gallery's window.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from PySide6.QtCore import QPoint, QRect, QUrl                  # noqa: E402
from PySide6.QtGui import QFont, QGuiApplication                 # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine, qmlRegisterSingletonInstance  # noqa: E402
from PySide6.QtQuick import QQuickWindow                         # noqa: E402
from PySide6.QtQuickControls2 import QQuickStyle                 # noqa: E402

import assemble                                                  # noqa: E402
from summit_wallpapers import backend as backend_module, wall    # noqa: E402
from summit_wallpapers.backend import Backend, url_path          # noqa: E402

STYLES = {0: "clear", 1: "float", 2: "stage"}


def pump(app: QGuiApplication, seconds: float, window: QQuickWindow | None = None) -> None:
    """Let the app run. A window parked off-screen is never drawn on its own, and a list view only creates
    its tiles when a frame is drawn, so WINDOW is drawn every 300 ms as a visible one would be."""
    end, frame = time.monotonic() + seconds, 0.0
    while time.monotonic() < end:
        app.processEvents()
        if window is not None and window.isVisible() and time.monotonic() >= frame:
            window.grabWindow()
            frame = time.monotonic() + 0.3
        time.sleep(0.01)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--styles", default="1,0,2")
    ap.add_argument("--tabs", default="0,1")
    ap.add_argument("--wait", type=float, default=6)
    ap.add_argument("--settings", action="store_true", help="also the Settings window (settings.png)")
    ap.add_argument("--store", action="store_true", help="as a new installation from the Microsoft Store shows it")
    ap.add_argument("--offer", action="store_true", help="with the offer of a button on the taskbar")
    ap.add_argument("--desk", type=Path, help="the desktop picture behind the glass (for screenshots with a "
                                              "freely licensed wallpaper)")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    QQuickStyle.setStyle("FluentWinUI3")          # as the app does
    app = QGuiApplication(sys.argv[:1])
    font = app.font()
    font.setStyleStrategy(QFont.NoSubpixelAntialias)
    app.setFont(font)
    qml = assemble.stage(HERE / "build" / "qml")

    # rendering switches looks: kept in memory, so the settings of a Summit running meanwhile are untouched
    memory = dict(wall.DEFAULTS) if args.store else wall.settings()
    wall.settings = lambda: dict(memory)
    wall.save_settings = lambda **changes: memory.update(changes) or dict(memory)
    if args.desk:                                 # the gallery asks `wall current` each time it opens
        wall.current = lambda: str(args.desk.resolve())
    if args.store:
        backend_module._packaged = lambda: True
    backend = Backend()
    backend.quiet = True
    backend.render_offset = QPoint(-20000, -20000)
    backend._on_taskbar_seen(args.offer, False)
    qmlRegisterSingletonInstance(Backend, "Summit.Native", 1, 0, "Backend", backend)
    engine = QQmlApplicationEngine()
    engine.addImportPath(str(qml))
    warnings: list[str] = []
    engine.warnings.connect(lambda ws: warnings.extend(w.toString() for w in ws))
    engine.load(QUrl.fromLocalFile(str(qml / "Main.qml")))
    if not engine.rootObjects():
        print("\n".join(warnings) or "Main.qml did not load")
        return 1
    root = engine.rootObjects()[0]
    gallery = next(w for w in app.topLevelWindows() if isinstance(w, QQuickWindow) and w.objectName() == "gallery")
    pump(app, 1.5)
    # Off-screen, a view's layers keep the first picture they drew, so tiles still loading stay blank in it.
    # One look at Discover first fills the image cache; every view drawn after that has its pictures at once.
    if "1" in args.tabs.split(","):
        root.setProperty("tab", 1)
        root.setProperty("open", True)
        pump(app, args.wait, gallery)
        root.setProperty("open", False)
        backend.setGalleryStyle((int(args.styles.split(",")[0]) + 1) % 3)   # the next view starts afresh
        pump(app, 0.5)

    for style in (int(s) for s in args.styles.split(",")):
        backend.setGalleryStyle(style)
        for tab in (int(t) for t in args.tabs.split(",")):
            root.setProperty("tab", tab)
            root.setProperty("open", True)
            pump(app, args.wait, gallery)
            geo = gallery.property("geo")
            shot = gallery.grabWindow()
            dpr = shot.devicePixelRatio() or 1
            slab = QRect(round(geo["slabX"] * dpr), round(geo["slabY"] * dpr),
                         round(geo["slabW"] * dpr), round(geo["slabH"] * dpr))
            name = args.out / f"{STYLES[style]}-{'library' if tab == 0 else 'discover'}.png"
            shot.copy(slab).save(str(name))
            print(f"saved {name}  ({slab.width()}x{slab.height()})")
        root.setProperty("open", False)
        pump(app, 0.5)

    if args.settings:
        backend.openSettings()
        pump(app, 1.0)
        window = next(w for w in app.topLevelWindows()
                      if isinstance(w, QQuickWindow) and w.title() == "Summit Wallpapers settings")
        window.setMaximumHeight(1200)             # down to the colour card; without this, Windows stops at the screen's height
        window.setHeight(906)
        pump(app, 1.5, window)
        name = args.out / "settings.png"
        window.grabWindow().save(str(name))
        print(f"saved {name}")

    backend.shutdown()
    print("QML warnings:", "none" if not warnings else "")
    for w in dict.fromkeys(warnings):
        print("  " + w)
    return 1 if warnings else 0


if __name__ == "__main__":
    sys.exit(main())
