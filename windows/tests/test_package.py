"""The Microsoft Store package: what it may change in Windows, and how Windows starts it. (What an installed one really
does is checked on a real Windows by tools/check_package.ps1.)"""
import contextlib
import os
import sys
import types
import winreg
import xml.dom.minidom
from pathlib import Path

import pytest

from summit_wallpapers import platform_win, sandbox, wall

WINDOWS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WINDOWS / "tools"))
import build_package                                            # noqa: E402

FAMILY = "MuhammadMuneeb.SummitWallpapers_wf70k0axm9a06"
ACCENT = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Accent"
SHADES = dict(zip(platform_win.SHADES, ("#f0c8a0", "#d89c67", "#aa713c", "#915a23", "#7b4607", "#542d00", "#2b1400")))


class Registry:
    """HKEY_CURRENT_USER in a dictionary, in place of the winreg module. WRITTEN lists every value touched."""
    HKEY_CURRENT_USER, KEY_SET_VALUE = winreg.HKEY_CURRENT_USER, winreg.KEY_SET_VALUE
    REG_SZ, REG_BINARY, REG_DWORD = winreg.REG_SZ, winreg.REG_BINARY, winreg.REG_DWORD

    def __init__(self, keys):
        self.keys, self.written = keys, []

    @contextlib.contextmanager
    def OpenKey(self, root, key, reserved=0, access=0):
        if key not in self.keys:
            raise FileNotFoundError(key)
        yield key

    @contextlib.contextmanager
    def CreateKeyEx(self, root, key, reserved=0, access=0):
        self.keys.setdefault(key, {})
        yield key

    def QueryValueEx(self, key, name):
        if name not in self.keys[key]:
            raise FileNotFoundError(name)
        return self.keys[key][name]

    def SetValueEx(self, key, name, reserved, kind, value):
        self.written.append((key, name))
        self.keys[key][name] = (value, kind)

    def DeleteValue(self, key, name):
        self.written.append((key, name))
        if name not in self.keys[key]:
            raise FileNotFoundError(name)
        del self.keys[key][name]


@pytest.fixture
def windows(monkeypatch):
    """Windows(build, packaged) starts one: Spotlight on, its automatic accent on, the old quality value set."""
    def start(build=26100, packaged=True, **accent) -> Registry:
        registry = Registry({
            ACCENT: {"AccentPalette": (bytes(range(32)), winreg.REG_BINARY), "AccentColorMenu": (0xFFD47800, winreg.REG_DWORD),
                     "StartColorMenu": (0xFFC06700, winreg.REG_DWORD)} if not accent else accent["values"],
            platform_win.DESKTOP_KEY: {"AutoColorization": (1, winreg.REG_DWORD), "JPEGImportQuality": (100, winreg.REG_DWORD)},
            platform_win.WALLPAPERS_KEY: {"BackgroundType": (3, winreg.REG_DWORD)},
            platform_win.SPOTLIGHT_KEY: {"EnabledState": (1, winreg.REG_DWORD)}})
        monkeypatch.setattr(platform_win, "winreg", registry)
        monkeypatch.setattr(platform_win, "broadcast_colours", lambda: None)
        monkeypatch.setattr(sandbox, "family_name", lambda: FAMILY if packaged else "")
        monkeypatch.setattr(sys, "getwindowsversion", lambda: types.SimpleNamespace(build=build))
        return registry
    return start


def test_the_package_writes_the_accent_and_nothing_else(windows):
    registry = windows()
    before = platform_win.accent_state()
    platform_win.write_accent(SHADES)
    assert platform_win.picture_mode() is True                 # Spotlight was on; Windows itself switches it off
    assert platform_win.drop_jpeg_quality() is False
    platform_win.set_start_at_login("Summit Wallpapers", None)
    platform_win.restore_accent_state(before)
    assert set(registry.written) == {(ACCENT, "AccentPalette"), (ACCENT, "AccentColorMenu"), (ACCENT, "StartColorMenu")}
    assert {key for key, _name in registry.written} == set(sandbox.OPEN_KEYS)


@pytest.mark.parametrize("key", [platform_win.DESKTOP_KEY, platform_win.WALLPAPERS_KEY, platform_win.RUN_KEY,
                                 r"Software\Microsoft\Windows\DWM", ACCENT + r"\Sub"])
def test_a_write_that_would_stay_private_is_refused(windows, key):
    registry = windows()
    with pytest.raises(PermissionError):
        platform_win._write(key, "Anything", 1)
    assert registry.written == []


@pytest.mark.parametrize("packaged", [True, False])
@pytest.mark.parametrize("values", [None, {}, {"AccentColorMenu": (0xFF00FF00, winreg.REG_DWORD)}])
def test_the_accent_comes_back_exactly(windows, packaged, values):
    """Same values, same types; a value that was not there is gone again."""
    registry = windows(packaged=packaged, **({} if values is None else {"values": dict(values)}))
    before = {key: dict(v) for key, v in registry.keys.items()}
    state = platform_win.accent_state()
    platform_win.write_accent(SHADES)
    palette, kind = registry.keys[ACCENT]["AccentPalette"]
    assert (kind, palette[12:15].hex()) == (winreg.REG_BINARY, "915a23")
    assert registry.keys[ACCENT]["AccentColorMenu"] == (0xFF235A91, winreg.REG_DWORD)
    platform_win.restore_accent_state(state)
    assert registry.keys == before


def test_the_store_version_leaves_windows_automatic_accent_to_you(windows):
    registry = windows()
    platform_win.write_accent(SHADES)
    assert registry.keys[platform_win.DESKTOP_KEY]["AutoColorization"][0] == 1 and platform_win.accent_clash()
    registry = windows(packaged=False)
    platform_win.write_accent(SHADES)
    assert registry.keys[platform_win.DESKTOP_KEY]["AutoColorization"][0] == 0 and not platform_win.accent_clash()


@pytest.mark.parametrize("build", [19045, 22631])
def test_before_24h2_the_store_version_says_it_cannot(windows, lib, tmp_path, build):
    from conftest import picture
    registry = windows(build=build)
    path = picture(tmp_path / "a.jpg")
    assert not platform_win.can_set_accent()
    with pytest.raises(wall.WallError, match="24H2"):
        wall.apply_accent(path)
    wall.save_settings(accent=True, lockScreen=False)
    wall.after_switch(path)                                      # quietly: the wallpaper itself did change
    assert registry.written == []
    windows(build=build, packaged=False)
    assert platform_win.can_set_accent()


def test_the_manifest_asks_for_nothing_it_does_not_need():
    """Microsoft refused unvirtualizedResources (24 December 2026), and nothing in Summit needs it any more."""
    manifest = build_package.manifest("Name", "CN=Publisher", "Someone", "1.0.0.0")
    doc = xml.dom.minidom.parseString(manifest.encode())
    asked = [e.getAttribute("Name") for tag in ("Capability", "rescap:Capability") for e in doc.getElementsByTagName(tag)]
    assert asked == ["internetClient", "runFullTrust"]
    assert "Virtualization" not in manifest
    # an installed package does not search PATH: without this, Qt's plugins do not find Qt and the app does not start
    paths = [e.getAttribute("FolderPath") for e in doc.getElementsByTagName("uap6:LoaderSearchPathEntry")]
    assert paths == [r"runtime\Lib\site-packages\PySide6"]


def test_the_package_knows_its_own_files(monkeypatch):
    monkeypatch.setattr(sandbox, "family_name", lambda: FAMILY)
    assert sandbox.local_data(r"C:\Users\me\AppData\Local") == rf"C:\Users\me\AppData\Local\Packages\{FAMILY}\LocalCache\Local"
    monkeypatch.setattr(sandbox, "family_name", lambda: "")
    assert sandbox.local_data(r"C:\Users\me\AppData\Local") == r"C:\Users\me\AppData\Local"


def test_the_menu_of_the_button_has_its_pictures(tmp_path):
    from PySide6.QtGui import QImage
    from summit_wallpapers import taskbar
    build_package.logos(tmp_path)
    for word, _text, _glyph in taskbar.MENU:
        picture = QImage(str(tmp_path / f"Menu-{word}.png"))
        assert picture.width() == 32 and any(picture.pixelColor(x, y).alpha() > 200 for x in range(32) for y in range(32))
        assert f'"{word}"' in build_package.SITECUSTOMIZE         # and the package starts with that word


def test_every_store_package_is_newer_than_the_one_before():
    versions = [build_package.package_version(*v) for v in (("1.3.3", 0), ("1.3.3", 1), ("1.3.3", 2), ("1.3.4", 0), ("1.4.0", 0))]
    numbers = [tuple(int(n) for n in v.split(".")) for v in versions]
    assert numbers == sorted(set(numbers)) and all(n[3] == 0 for n in numbers)
    assert numbers[0] > (1, 3, 3, 0)                              # the first package sent, before this scheme


RUNTIME = r"C:\Program Files\WindowsApps\Summit\runtime"
ALIAS = r"C:\Users\me\AppData\Local\Microsoft\WindowsApps\wall.exe"


@pytest.mark.parametrize("executable, command, runs", [
    (RUNTIME + r"\pythonw.exe", [RUNTIME + r"\pythonw.exe"], ("start", ["Summit Wallpapers"])),
    (RUNTIME + r"\pythonw.exe", [RUNTIME + r"\pythonw.exe", "settings"], ("start", ["Summit Wallpapers", "--settings"])),
    (RUNTIME + r"\pythonw.exe", [RUNTIME + r"\pythonw.exe", "some.py"], None),
    (ALIAS, ["wall"], ("wall", [])),
    (ALIAS, ["wall", "next"], ("wall", ["next"])),
    (ALIAS, ["wall", "help"], ("wall", ["help"])),
    (ALIAS, [ALIAS, "-m", "summit_wallpapers.wall", "after-switch", "a.jpg"], None),    # wall's own helper
    (RUNTIME + r"\python.exe", ["wall.exe", "current"], ("wall", ["current"])),
    (RUNTIME + r"\python.exe", [RUNTIME + r"\python.exe", "some.py"], None),
])
def test_windows_starts_the_right_thing(monkeypatch, tmp_path, executable, command, runs):
    ran = []
    for name in ("start", "wall"):
        main = lambda argv, name=name: ran.append((name, argv)) or 0            # noqa: E731
        monkeypatch.setitem(sys.modules, f"summit_wallpapers.{name}", types.SimpleNamespace(main=main))
    monkeypatch.setattr(sys, "executable", executable)
    monkeypatch.setattr(sys, "orig_argv", command)
    monkeypatch.setattr(os, "_exit", lambda code: (_ for _ in ()).throw(SystemExit(code)))
    (tmp_path / "next").write_text("raise RuntimeError('a file called next was run as a script')")
    monkeypatch.chdir(tmp_path)
    with contextlib.suppress(SystemExit):
        exec(compile(build_package.SITECUSTOMIZE, "sitecustomize.py", "exec"), {})
    assert ran == ([runs] if runs else [])
