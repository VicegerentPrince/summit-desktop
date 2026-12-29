import sys
from pathlib import Path

import pytest

WINDOWS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WINDOWS))


def pytest_collection_modifyitems(items):
    """test_qml_load goes first: once any QML engine has loaded QtQuick, PySide 6.12 cannot register the app's Backend
    any more ('Cannot assign object of type "QQmlListModel" to list property "data"'). The app registers it first too."""
    items.sort(key=lambda item: item.path.name != "test_qml_load.py")


@pytest.fixture
def lib(tmp_path, monkeypatch):
    """wall with its folders in a temporary place and Windows faked: what was "shown" is recorded instead."""
    from summit_wallpapers import platform_win, wall

    for name, sub in (("LIB", "Wallpapers"), ("THUMBS", "thumbs"), ("CONVERTED", "converted")):
        folder = tmp_path / sub
        folder.mkdir()
        monkeypatch.setattr(wall, name, str(folder))
    monkeypatch.setattr(wall, "STATE", str(tmp_path / "state" / "wallpaper"))
    monkeypatch.setattr(wall, "SETTINGS", str(tmp_path / "settings.json"))
    monkeypatch.setattr(wall, "DAILY", str(tmp_path / "state" / "daily.json"))
    monkeypatch.setattr(wall, "ACCENT_BACKUP", str(tmp_path / "accent.json"))
    monkeypatch.setattr(wall, "MARKS", str(tmp_path / "state" / "marks.json"))
    shown: list[str] = []                 # what the main screen showed, in order
    per_screen: dict[str, str] = {}       # and each screen, by device id

    def set_wallpaper(path, monitor=None):
        if monitor is None or monitor == "MAIN":
            shown.append(path)
        for mid in ([monitor] if monitor else ["MAIN", "RIGHT"]):
            per_screen[mid] = path
    monkeypatch.setattr(platform_win, "get_wallpaper", lambda: shown[-1] if shown else "")
    monkeypatch.setattr(platform_win, "set_wallpaper", set_wallpaper)
    monkeypatch.setattr(platform_win, "wallpapers", lambda: list(per_screen.values()))
    monkeypatch.setattr(platform_win, "screens", lambda: ["MAIN", "RIGHT"])
    monkeypatch.setattr(wall, "_per_screen_for_tests", per_screen, raising=False)
    monkeypatch.setattr(platform_win, "picture_mode", lambda: False)
    monkeypatch.setattr(platform_win, "spotlight_enabled", lambda: False)
    monkeypatch.setattr(platform_win, "screen_modes", lambda: [(1920, 1080)])
    return tmp_path / "Wallpapers", shown


def picture(path, width=1600, height=900, colour="#3a7bd5", fmt=None) -> str:
    from PySide6.QtGui import QColor, QImage
    img = QImage(width, height, QImage.Format_RGB32)
    img.fill(QColor(colour))
    assert img.save(str(path), fmt, 92), f"could not write {path}"
    return str(path)
