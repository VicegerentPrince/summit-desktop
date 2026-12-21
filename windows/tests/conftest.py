import sys
from pathlib import Path

import pytest

WINDOWS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WINDOWS))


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
    shown: list[str] = []
    monkeypatch.setattr(platform_win, "get_wallpaper", lambda: shown[-1] if shown else "")
    monkeypatch.setattr(platform_win, "set_wallpaper", shown.append)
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
