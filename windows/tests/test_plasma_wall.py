"""The Plasma widget's own script (contents/code/wall): which picture is in use, and how it sets one. It talks to
Plasma, which is made up here, in the words Plasma 6 uses. Kept with the other tests so that they run together, on
Windows too."""
import json
import os
import re
import subprocess
import types
import urllib.parse
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "widgets-panel" / "wallpapers" / "contents" / "code" / "wall"
ENTRY = '      dict entry(\n         string "%s"\n         variant             %s\n      )\n'


class Plasma:
    """Answers the programs `wall` runs. IMAGE None: this kind of wallpaper has no such setting."""
    image, plugin, theme, dark, screen, trouble = "", "org.kde.image", "", True, (2560, 1440), None

    def __init__(self):
        self.ran = []                         # what was run, except for questions

    def run(self, args, **_):
        said, code = "", 0
        if args[-2:-1] == ["org.kde.PlasmaShell.evaluateScript"] or args[0] in ("plasma-apply-wallpaperimage", "kwriteconfig6"):
            self.ran.append(args)
        elif args[0] == "dbus-send":
            if isinstance(self.trouble, Exception):
                raise self.trouble
            entries = [("FillMode", "int32 2"), ("ImageDefault", 'string ""'), ("PreviewImage", 'string "null"')]
            entries += [("Image", f'string "{self.image}"')] if self.image is not None else []
            entries += [("SlidePaths", 'array [\n               string "Image"\n            ]')]
            entries += [("wallpaperPlugin", f'string "{self.plugin}"')]
            said = "method return time=1.5 sender=:1.3 -> destination=:1.9 serial=3 reply_serial=2\n   array [\n"
            said, code = ("", 1) if self.trouble else (said + "".join(ENTRY % e for e in entries) + "   ]\n", 0)
        elif args[0] == "kreadconfig6":
            said = {"LookAndFeelPackage": self.theme, "BackgroundNormal": "20,22,24" if self.dark else "240,240,241"}.get(
                args[args.index("--key") + 1], "") + "\n"
        elif args[0] == "plasma-apply-colorscheme":
            said = "You have the following color schemes on your system:\n * MadeUp (current color scheme)\n"
        elif args[0] == "kscreen-doctor":
            size = dict(width=self.screen[0], height=self.screen[1])
            said = json.dumps(dict(outputs=[dict(connected=True, enabled=True, currentModeId="1", modes=[dict(id="1", size=size)])]))
        return subprocess.CompletedProcess(args, code, said, "")


@pytest.fixture
def wall(tmp_path, monkeypatch):
    """(wall, plasma, files): the script with its folders in a temporary place. one.jpg was the last it has set."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_DATA_DIRS", str(tmp_path / "none"))
    module, plasma = types.ModuleType("plasma_wall"), Plasma()
    exec(compile(SCRIPT.read_text(encoding="utf-8"), str(SCRIPT), "exec"), module.__dict__)
    module.subprocess = types.SimpleNamespace(run=plasma.run, Popen=plasma.run, DEVNULL=None,
                                              SubprocessError=subprocess.SubprocessError)
    files = {}
    for name in ("Wallpapers/one.jpg", "Wallpapers/two.jpg", "Wallpapers/100% #1 a b.jpg", "elsewhere/mine 50%25.jpg",
                 "frosted/frost-0123456789ab.jpg"):
        files[Path(name).name] = file = tmp_path / name
        file.parent.mkdir(exist_ok=True)
        file.write_bytes(b"x")
    module.LIB, module.FROST_DIR, module.STATE = str(tmp_path / "Wallpapers"), str(tmp_path / "frosted"), str(tmp_path / "state")
    module.FROST_FLAG, module.ACCENT_FLAG, module.WELCOME = (str(tmp_path / f"no-{n}") for n in ("frost", "accent", "welcome"))
    (tmp_path / "state").write_text(f"{files['one.jpg']}\n", encoding="utf-8")
    return module, plasma, files


@pytest.mark.parametrize("encoded", [False, True], ids=["plain", "address"])       # Plasma's own command, System Settings
@pytest.mark.parametrize("setting,shown", [
    ("Wallpapers/two.jpg", "two.jpg"),
    ("Wallpapers/100% #1 a b.jpg", "100% #1 a b.jpg"),
    ("elsewhere/mine 50%25.jpg", "mine 50%25.jpg"),
    ("frosted/frost-0123456789ab.jpg", "one.jpg"),                                 # stands for the one `wall` has set
    ("gone.jpg", None),
])
def test_it_is_what_plasma_shows(wall, tmp_path, setting, shown, encoded):
    module, plasma, files = wall
    path = str(tmp_path / setting)
    plasma.image = "file://" + (urllib.parse.quote(path) if encoded else path)
    assert module.current() == (str(files[shown]) if shown else "")


def test_a_setting_that_names_nothing(wall):
    module, plasma, files = wall
    plasma.image = "null"
    assert module.current() == ""


@pytest.mark.parametrize("name", ["two.jpg", "a b.jpg", "100% #1.jpg", "it's.jpg", "h\u00f6he #2.jpg"])
def test_plasma_is_told_so_that_it_understands(wall, name):
    """Of a bare path it would lose what follows a #, and its own command refuses a '."""
    module, plasma, files = wall
    path = os.path.join(module.LIB, name)
    Path(path).write_bytes(b"x")
    assert module.apply(path) == path
    desktop, lock = plasma.ran
    if desktop[0] == "plasma-apply-wallpaperimage":
        assert desktop[1:] == [path] and not re.search("[%#?']", name)
    else:
        told = json.loads(re.match(r'string:var url = (".*?"); desktops\(\)\.forEach', desktop[-1])[1])
        assert re.fullmatch(r"file://[\w/.%~-]+", told, re.A) and urllib.parse.unquote(told) == "file://" + path
    assert urllib.parse.unquote(lock[-1]) == "file://" + path and "#" not in lock[-1]
    plasma.image = lock[-1]
    assert module.current() == module.last() == path


def package(folder, *names):
    for name in names:
        file = folder / "contents" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"x")
    return folder


@pytest.mark.parametrize("plugin", ["org.kde.color", "org.kde.potd"])
def test_without_a_picture_none_is_in_use(wall, tmp_path, plugin):
    module, plasma, files = wall
    package(tmp_path / "data" / "wallpapers" / "Next", "images/1920x1080.png")           # not this one either
    plasma.image, plasma.plugin = None, plugin
    assert module.current() == ""


@pytest.mark.parametrize("trouble", ["no such name", FileNotFoundError("dbus-send"), subprocess.TimeoutExpired("dbus-send", 3)])
def test_without_an_answer_it_is_the_last_one_set(wall, trouble):
    module, plasma, files = wall
    plasma.trouble = trouble
    assert module.current() == str(files["one.jpg"])


@pytest.mark.parametrize("screen,ending,dark,picture", [
    ((2560, 1440), "", True, "images_dark/3840x2160.jxl"), ((2560, 1440), "", False, "images/3840x2160.jxl"),
    ((2560, 1440), "#light", True, "images/3840x2160.jxl"), ((2560, 1440), "/#dark", False, "images_dark/3840x2160.jxl"),
    ((1080, 1920), "", False, "images/1080x1920.jxl"), ((5120, 1440), "/", False, "images/7680x2160.jxl"),
])
def test_one_of_plasmas_own_is_a_folder(wall, tmp_path, screen, ending, dark, picture):
    """With a picture for each shape of screen, and others for dark colours."""
    module, plasma, files = wall
    names = [f"{kind}/{size}.jxl" for kind in ("images", "images_dark") for size in ("1920x1080", "3840x2160", "1080x1920", "7680x2160")]
    folder = package(tmp_path / "Next", *names, "images/notes.txt", "screenshot.jpg")
    plasma.image, plasma.screen, plasma.dark = f"file://{folder}{ending}", screen, dark
    assert Path(module.current()) == folder / "contents" / picture


@pytest.mark.parametrize("theme,expected", [("fedora", "F45"), ("", "Next"), ("not.installed", "Next")])
def test_until_somebody_chooses_it_is_the_themes_own(wall, tmp_path, theme, expected):
    module, plasma, files = wall
    plasma.theme = theme
    for name in ("F45", "Next"):
        package(tmp_path / "data" / "wallpapers" / name, "images/1920x1080.png")
    package(tmp_path / "data" / "plasma" / "look-and-feel" / "fedora", "defaults").joinpath("contents", "defaults").write_text(
        "[kdeglobals][General]\nColorScheme=Fedora\n\n[Wallpaper]\n# Image=Old\nImage=F45\n\n[Icons]\nImage=no\n", encoding="utf-8")
    assert Path(module.current()) == tmp_path / "data" / "wallpapers" / expected / "contents" / "images" / "1920x1080.png"


def test_next_goes_on_from_the_last_of_the_library(wall, monkeypatch):
    """...when what is shown is not in it."""
    module, plasma, files = wall
    monkeypatch.setattr(module, "apply", lambda path: os.path.basename(path))
    plasma.image = f"file://{files['mine 50%25.jpg']}"
    assert module.step(+1) == "two.jpg"
    plasma.image = f"file://{files['two.jpg']}"
    assert module.step(-1) == "one.jpg"
