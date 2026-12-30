"""The gallery as Windows runs it: staged from the Plasma widget, every look on both tabs and the Settings window
load without a single QML warning. Fails at once when a change to the Plasma gallery needs something the
Windows shims (Summit.Kit) do not provide yet."""
import ctypes
import re
import time
from contextlib import contextmanager
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QMetaObject, QObject, QUrl, Slot, qInstallMessageHandler
from PySide6.QtGui import QColor, QImage
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent, QQmlExpression, qmlRegisterSingletonInstance
from PySide6.QtQuick import QQuickItem
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication

import assemble
from summit_wallpapers.backend import Backend, url_path


class QuietBackend(Backend):
    """The real backend, but wall commands are only recorded: nothing changes on this computer."""

    def __init__(self):
        super().__init__()
        self.quiet = True
        self.calls = []

    @Slot("QVariantList", str)
    def run(self, argv, tag):
        self.calls.append((list(argv), tag))


@pytest.fixture(scope="module")
def gallery(tmp_path_factory):
    QQuickStyle.setStyle("FluentWinUI3")
    app = QApplication.instance() or QApplication([])
    qml = assemble.stage(tmp_path_factory.mktemp("qml"))
    backend = QuietBackend()
    qmlRegisterSingletonInstance(QuietBackend, "Summit.Native", 1, 0, "Backend", backend)
    messages: list[str] = []
    qInstallMessageHandler(lambda kind, context, text: messages.append(text))
    engine = QQmlApplicationEngine()
    engine.addImportPath(str(qml))
    engine.warnings.connect(lambda ws: messages.extend(w.toString() for w in ws))
    engine.load(QUrl.fromLocalFile(str(qml / "Main.qml")))
    yield app, engine, qml, backend, messages
    backend.shutdown()


_alive: list = []     # components and what they made, kept as the app keeps its views
_in_window: list = []  # what they made, with its parent: once Python forgets the parent, it cannot reach these either
PATIENCE = 20          # seconds: a busy computer is no mistake


def _clear_window():
    """A look left there would load the next test's pictures too, and Qt's word on them would come any time."""
    for obj, parent in _in_window:
        obj.deleteLater()
    _in_window.clear()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


@pytest.fixture(autouse=True)
def _window():
    yield
    _clear_window()


def _create(engine, path: Path, properties: dict | None = None, parent=None) -> QObject:
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(path)))
    obj = component.createWithInitialProperties(properties or {})
    assert obj is not None, "\n".join(e.toString() for e in component.errors())
    if parent is not None:
        obj.setParent(parent)
        if isinstance(obj, QQuickItem):
            obj.setParentItem(parent)
        _in_window.append((obj, parent))
    _alive.extend((component, obj))
    return obj


@contextmanager
def _library(gallery, pictures: Path, thumbs: Path, names: list[str]):
    """The library holds these pictures for a while, and those of them that are in THUMBS have a thumbnail."""
    app, engine, qml, backend, messages = gallery
    root = engine.rootObjects()[0]

    def js(code):
        run = QQmlExpression(engine.contextForObject(root), root, code)
        value = run.evaluate()[0]
        assert not run.hasError(), run.error().toString()
        return value
    image = QImage(64, 36, QImage.Format_RGB32)
    image.fill(QColor("teal"))
    pictures.mkdir(parents=True, exist_ok=True)
    thumbs.mkdir(parents=True, exist_ok=True)
    for name in names:
        assert image.save(str(pictures / name))
    there = len(list(thumbs.iterdir()))
    try:
        js(f"filesModel.folder = '{pictures.as_uri()}'; thumbFiles.folder = '{thumbs.as_uri()}'")
        end = time.monotonic() + PATIENCE
        while (js("files.count"), js("thumbFiles.count")) != (len(names), there) or \
                Path(js("files.get(0, 'filePath')")).parent != pictures:
            assert time.monotonic() < end
            app.processEvents()
        yield
    finally:
        _clear_window()                                                  # first what shows them
        js("filesModel.folder = Qt.binding(() => root.loaded ? Backend.libraryModel : Backend.ownFolder);"
           " thumbFiles.folder = Qt.binding(() => root.loaded ? Backend.thumbsModel : Backend.ownFolder); root.current = ''")


def test_main_loads(gallery):
    app, engine, qml, backend, messages = gallery
    assert engine.rootObjects(), messages
    app.processEvents()
    assert [argv for argv, tag in backend.calls] == [["current"], ["size"]]
    assert messages == []


@pytest.mark.parametrize("view", ["Clear", "Float", "Stage"])
@pytest.mark.parametrize("tab", [0, 1])
def test_every_look_loads_on_both_tabs(gallery, view, tab):
    app, engine, qml, backend, messages = gallery
    root = engine.rootObjects()[0]
    root.setProperty("tab", tab)
    source = QQuickItem(root)
    _alive.append(source)
    desk = _create(engine, qml / "gallery" / "Scene.qml", {"sourceItem": source}, parent=root)
    item = _create(engine, qml / "views" / f"{view}.qml", {"app": root, "desk": desk}, parent=root)
    assert QMetaObject.invokeMethod(item, "opened")
    for _ in range(5):
        app.processEvents()
    assert messages == []
    # Discover has not been opened yet, so nothing has gone to Wallhaven
    assert QQmlExpression(engine.contextForObject(root), root, "discover.asking.length").evaluate()[0] == 0


@pytest.mark.parametrize("upwards", [False, True])
@pytest.mark.parametrize("width", [420, 656, 750, 928, 1400])
def test_every_topic_has_a_place_of_its_own(gallery, width, upwards):
    """Unfolded, all of them are there, none over another or under the button. Folded, the one you pick is in view."""
    app, engine, qml, backend, messages = gallery
    root = engine.rootObjects()[0]
    names = QQmlExpression(engine.contextForObject(root), root, "discover.topics").evaluate()[0].toVariant()
    topics = _create(engine, qml / "gallery" / "Topics.qml", {"width": width, "upwards": upwards, "model": names})
    app.processEvents()

    def js(code):                             # with the ids inside Topics.qml
        value = QQmlExpression(engine.contextForObject(topics.childItems()[0]), topics, code).evaluate()[0]
        return value.toVariant() if hasattr(value, "toVariant") else value
    chips, button = js("plan.chips"), js("all.width")
    assert len(chips) == len(names) == 31
    lines = {}
    for chip in chips:
        lines.setdefault(chip["y"], []).append(chip)
    assert len(lines) == js("plan.lines") and sorted(lines)[-1 if upwards else 0] == 0
    for y, line in lines.items():
        assert line[0]["x"] == 0 and line[-1]["x"] + line[-1]["w"] <= width - (button + 8 if y == 0 else 0) + 0.01
        assert all(a["x"] + a["w"] + 5.99 <= b["x"] for a, b in zip(line, line[1:]))
        assert all(c["w"] >= c["own"] for c in line)
    for (label, key), chip in zip([n[:2] for n in names], chips):
        topics.setProperty("currentKey", key)
        assert js("slide.target") <= chip["at"] and chip["at"] + chip["own"] <= js("slide.target + shownWidth"), label
    assert messages == []


def test_the_wall_of_glass_goes_once_no_picture_is_awaited(gallery, tmp_path):
    """It stands where pictures are still to come. One of these cannot be read and one has no address at all: they are
    not waited for either. And pictures thrown away before they came are not waited for any longer."""
    app, engine, qml, backend, messages = gallery
    root = engine.rootObjects()[0]
    image = QImage(64, 36, QImage.Format_RGB32)
    image.fill(QColor("teal"))
    assert image.save(str(tmp_path / "there.png"))
    addresses = [(tmp_path / name).as_uri() if name else "" for name in ["there.png"] * 6 + ["gone.png", ""]]
    source = QQuickItem(root)
    _alive.append(source)
    desk = _create(engine, qml / "gallery" / "Scene.qml", {"sourceItem": source}, parent=root)
    wall = _create(engine, qml / "gallery" / "Gallery.qml",
                   {"app": root, "mode": 1, "scene": desk, "width": 800, "height": 600}, parent=root)

    def js(code):                             # with the ids inside Gallery.qml
        run = QQmlExpression(engine.contextForObject(wall.childItems()[0]), wall, code)
        value = run.evaluate()[0]
        assert not run.hasError(), run.error().toString()
        return value

    def add(thumbs):
        js("; ".join("app.results.append({ file: '%d', ask: '', from: '', thumb: '%s', spare: '', full: '', wide: 3840, high: 2160,"
                     " bytes: 1, colour: '' })" % (n, thumb) for n, thumb in enumerate(thumbs)) + "; grid.forceLayout()")

    def until(condition):
        end = time.monotonic() + PATIENCE
        while not js(condition):
            assert time.monotonic() < end, f"still not {condition}: {js('awaited')} awaited"
            app.processEvents()
            app.sendPostedEvents(None, QEvent.DeferredDelete)
            time.sleep(0.005)
    try:
        assert not js("panes.shown")
        js("app.discover.loading = true")
        assert js("panes.shown")              # nothing there yet, and more on its way
        add(addresses)
        js("app.discover.loading = false")
        assert js("awaited") >= 6 and js("panes.shown")
        until("awaited === 0 && !panes.shown")
        js("app.results.clear(); grid.forceLayout()")
        add(addresses)
        js("app.results.clear(); grid.forceLayout()")
        until("awaited === 0 && !panes.shown")
    finally:
        js("app.discover.loading = false; app.results.clear()")
    assert [m for m in messages if "gone.png" not in m] == []
    messages.clear()                          # Qt said that it could not open that one


def test_a_look_leaves_nothing_running_behind(gallery):
    """Another look is chosen while the glass of this one still moves. What followed it has to stop: it would draw the
    window again and again, for as long as the app runs."""
    app, engine, qml, backend, messages = gallery
    root = engine.rootObjects()[0]
    popup = root.property("popup")

    def js(code):                             # with the ids inside Popup.qml
        run = QQmlExpression(engine.contextForObject(popup.contentItem().childItems()[0]), popup, code)
        value = run.evaluate()[0]
        assert not run.hasError(), run.error().toString()
        return value
    try:
        js("content.active = true")
        for look in ("Clear", "Float", "Stage"):
            js("content.setSource('views/%s.qml', { app: dlg.app, desk: deskScene }); dlg.app.tab = 1 - dlg.app.tab" % look)
            if look == "Clear":
                assert js("deskScene.tracking")          # its tabs are on their way
        assert not js("deskScene.tracking")
    finally:
        js("content.active = false; dlg.app.tab = 0")
    assert messages == []


@pytest.mark.parametrize("view", ["Clear", "Float", "Stage"])
def test_the_gallery_opens_at_the_wallpaper_in_use(gallery, tmp_path, view):
    """...although Plasma says only a moment later which one that is. After that moment nothing moves by itself."""
    app, engine, qml, backend, messages = gallery
    root = engine.rootObjects()[0]
    source = QQuickItem(root)
    _alive.append(source)
    desk = _create(engine, qml / "gallery" / "Scene.qml", {"sourceItem": source}, parent=root)
    with _library(gallery, tmp_path / "pictures", tmp_path / "thumbs", [f"{n}.png" for n in range(40)]):
        look = _create(engine, qml / "views" / f"{view}.qml", {"app": root, "desk": desk, "width": 900, "height": 600}, parent=root)

        def js(code, of=look.childItems()[0]):                           # with the ids inside that look
            run = QQmlExpression(engine.contextForObject(of), of, code)
            value = run.evaluate()[0]
            assert not run.hasError(), run.error().toString()
            return value

        def use(n):
            js(f"app.current = app.urlPath(app.files.get({n}, 'filePath'))")
            for _ in range(3):
                app.processEvents()
            assert js("library.currentIndex") == n

        def in_view(n):
            return js("library.firstLine") <= js(f"Math.floor({n} / library.perLine)") <= js("library.lastLine")
        use(0)
        js("v.opened()")
        assert in_view(0) and not in_view(39)
        use(39)
        assert in_view(39) and not in_view(0)
        assert view != "Float" or not js("v.scrolledDown")           # its labels leave when somebody scrolls
        inside = js("library").childItems()[0]                       # and with the ids inside Gallery.qml
        end = time.monotonic() + PATIENCE
        while js("opening.running", inside):
            assert time.monotonic() < end
            app.processEvents()
        use(0)
        assert in_view(39) and not in_view(0)
    assert messages == []


@pytest.mark.parametrize("before", [False, True], ids=["first time", "with thumbnails"])
def test_the_library_stands_on_glass_the_first_time(gallery, tmp_path, before):
    """Every picture is read in full then, which takes a while. Later the thumbnails are there at once: no glass."""
    app, engine, qml, backend, messages = gallery
    root = engine.rootObjects()[0]
    names = [f"{n}.png" for n in range(30)]
    image = QImage(64, 36, QImage.Format_RGB32)
    image.fill(QColor("teal"))
    (tmp_path / "thumbs").mkdir()
    if before:
        assert all(image.save(str(tmp_path / "thumbs" / name.replace(".png", ".jpg"))) for name in names)
    source = QQuickItem(root)
    _alive.append(source)
    desk = _create(engine, qml / "gallery" / "Scene.qml", {"sourceItem": source}, parent=root)
    with _library(gallery, tmp_path / "pictures", tmp_path / "thumbs", names):
        wall = _create(engine, qml / "gallery" / "Gallery.qml",
                       {"app": root, "mode": 0, "columns": 3, "scene": desk, "width": 800, "height": 600}, parent=root)

        def js(code):                         # with the ids inside Gallery.qml
            run = QQmlExpression(engine.contextForObject(wall.childItems()[0]), wall, code)
            value = run.evaluate()[0]
            assert not run.hasError(), run.error().toString()
            return value
        js("grid.forceLayout()")
        assert js("panes.shown") is not before
        app.processEvents()
        assert (js("grid.cacheBuffer") == 0) is not before           # what is in view comes first
        came, end = False, time.monotonic() + PATIENCE
        while js("awaited > 0 || panes.shown || !grid.itemAtIndex(0).arrived"):
            assert time.monotonic() < end and not (before and js("panes.shown"))
            assert not (came and js("awaited > 0"))                  # the rows out of view follow, and are not waited for
            came = js("awaited === 0")
            app.processEvents()
        assert js("grid.cacheBuffer") > 0
        tile = "grid.itemAtIndex(0)"
        if before:
            assert js(f"{tile}.picture == {tile}.small")
        else:                                 # its thumbnail is made only now: loading that one too would make it blink
            name, picture = js(f"{tile}.fileBaseName"), js(f"String({tile}.picture)")
            assert image.save(str(tmp_path / "thumbs" / f"{name}.jpg"))
            while not js(f"app.thumbSet['{name}'] === true"):
                assert time.monotonic() < end
                app.processEvents()
            assert js(f"{tile}.small") != "" and js(f"String({tile}.picture)") == picture
    # the thumbnails are not where the app keeps its own: it took the pictures
    messages[:] = [m for m in messages if "Cannot open" not in m]
    assert messages == []


def test_undo_leads_to_the_picture_before(gallery, tmp_path):
    """...and not to the one just picked: Qt's folder model spells its drive small (c:/…), Windows large."""
    app, engine, qml, backend, messages = gallery
    root = engine.rootObjects()[0]

    def js(code):
        run = QQmlExpression(engine.contextForObject(root), root, code)
        value = run.evaluate()[0]
        assert not run.hasError(), run.error().toString()
        return value
    assert js("urlPath('c:/x/y.jpg')") == url_path("C:\\x\\y.jpg") == url_path("c:\\x\\y.jpg") == "/C:/x/y.jpg"
    image = QImage(64, 36, QImage.Format_RGB32)
    image.fill(QColor("teal"))
    assert all(image.save(str(tmp_path / name)) for name in ("a.png", "b.png"))
    a, b = (url_path(str(tmp_path / name)) for name in ("a.png", "b.png"))
    picked = (tmp_path / "b.png").as_posix()
    picked = picked[0].lower() + picked[1:]
    try:
        js(f"current = '{a}'; previous = ''")
        js(f"use('{picked}')")
        backend.done.emit("set", 0, b, "")
        backend.wallpaperChanged.emit(b)                 # Windows says so too
        assert (js("current"), js("previous"), js("toastUndo")) == (b, a, True)
        backend.calls.clear()
        js(f"use('{picked}')")                           # in use already: nothing to change, nothing to take back
        assert (backend.calls, js("previous")) == ([], a)
        js("undo()")
        assert (backend.calls, js("current")) == ([(["set", a], "set")], a)
    finally:
        js("current = ''; previous = ''; toastText = ''; toastUndo = false; inFlight = ({})")
    assert messages == []


def test_the_gallery_learns_how_large_each_picture_is(gallery):
    app, engine, qml, backend, messages = gallery
    root = engine.rootObjects()[0]
    backend.done.emit("thumbs", 0, "1600x900 a b.jpg\n3840x2160 100% #1.png\n2 thumbnails in C:\\x", "")
    backend.done.emit("thumbs", 0, "2 thumbnails in C:\\x", "")          # asked without --sizes: nothing is forgotten
    assert root.property("sizes").toVariant() == {"a b.jpg": "1600 × 900", "100% #1.png": "3840 × 2160"}
    assert messages == []


def test_settings_window_loads(gallery):
    app, engine, qml, backend, messages = gallery
    _create(engine, qml / "Settings.qml")
    app.processEvents()
    assert messages == []


def test_a_picture_still_being_copied_shows_once_it_is_there(gallery, tmp_path):
    """Nobody may read a file while Windows copies it: the tile asks again instead of staying empty."""
    app, engine, qml, backend, messages = gallery
    file = tmp_path / "Nature #12.png"
    image = QImage(64, 36, QImage.Format_RGB32)
    image.fill(QColor("teal"))
    assert image.save(str(file))
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.CreateFileW.restype = ctypes.c_void_p
    copying = kernel32.CreateFileW(str(file), 0x40000000, 0, None, 3, 0, None)     # for writing, shared with nobody
    tile = _create(engine, qml / "Summit" / "Kit" / "ShadowedImage.qml",
                   {"asynchronous": True, "source": QUrl.fromLocalFile(str(file))})

    def comes_to(status, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            if QQmlExpression(engine.rootContext(), tile, "status").evaluate()[0] == status:
                return True
            time.sleep(0.01)
        return False
    ready, error = 1, 3                       # Image.Ready, Image.Error
    assert comes_to(error, 5)
    kernel32.CloseHandle(ctypes.c_void_p(copying))
    assert comes_to(ready, 5)
    messages.clear()                          # Qt said that it could not open it


def test_paths_and_addresses_are_made_for_windows(gallery):
    """No path becomes an address unencoded, and no text says ~ (assemble.py's FOR_WINDOWS)."""
    _, _, qml, _, _ = gallery
    left = [f"{p.name}: {found}" for p in [*(qml / "gallery").glob("*.qml"), *(qml / "views").glob("*.qml")]
            for found in re.findall(r'"file://" \+.*|\.thumbs \+ \w+ \+.*|~/\S+', p.read_text(encoding="utf-8"))]
    assert left == []


def test_no_kde_import_is_left(gallery):
    _, _, qml, _, _ = gallery
    offenders = [p.name for p in qml.rglob("*.qml") if re.search(r"^import org\.kde\.", p.read_text(encoding="utf-8"), re.M)]
    assert offenders == []


def test_every_icon_the_gallery_asks_for_has_a_windows_glyph(gallery):
    """A new icon in the Plasma gallery would otherwise show as an empty button on Windows."""
    _, _, qml, _, _ = gallery
    glyphs = (qml / "Summit" / "Kit" / "glyphs.js").read_text(encoding="utf-8")
    paths = set(re.findall(r'^    "([a-z0-9-]+)": "M', glyphs, re.M))
    names = dict(re.findall(r'^    "([a-z0-9-]+)": "([a-z0-9-]+)",?$', glyphs, re.M))
    asked = set()
    for f in list((qml / "gallery").glob("*.qml")) + list((qml / "views").glob("*.qml")):
        text = f.read_text(encoding="utf-8")
        asked |= set(re.findall(r'(?:icon|iconName|source|icon\.name)\s*:\s*[^"\n]*"([a-z0-9-]+(?:-symbolic)?)"', text))
    asked = {a for a in asked if a.endswith("-symbolic") or a in names or a in ("view-refresh",)}
    missing = sorted(a for a in asked if names.get(a, a) not in paths)
    assert asked and missing == []
