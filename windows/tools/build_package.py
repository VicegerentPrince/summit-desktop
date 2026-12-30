"""Build the Microsoft Store package's contents: build/package, ready for `makeappx pack` (done by CI).

    uv run python tools/build_package.py [--name N --publisher P --publisher-name D] [--out FOLDER]

The identity values are the app's, from Partner Center (Product identity); the defaults are Summit Wallpapers'.

What goes in, and why it runs under Smart App Control with no certificate of ours:
  runtime/     Python's official embeddable runtime (every .exe/.dll/.pyd signed by the Python Software
               Foundation) with PySide6-Essentials (every binary signed by The Qt Company)
  app/         Summit's own code and the staged QML: Python and QML text, which Windows does not check
  Assets/      the logos the Start menu and the Store show
The build refuses to finish if any program file in the package is unsigned.

There is no launcher of our own: Windows starts runtime/pythonw.exe (or runtime/python.exe for the `wall`
alias) with no arguments, and app/sitecustomize.py, which Python runs first, starts Summit or `wall`.

An installed package is not a folder of the same files: Windows looks for its DLLs only where the manifest says, and
keeps its registry and AppData writes private. tools/check_package.ps1 installs one and checks both (done by CI).
"""
from __future__ import annotations

import argparse
import io
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

PYTHON = "3.13.17"                 # the python.org release the venv uses too
PYSIDE = "6.12.1"
# The Store takes each package version once. Raise this to send another package of the same Summit version, and put
# it back to 0 when VERSION goes up: Summit 1.3.3 with REVISION 1 is package 1.3.301.0.
REVISION = 0
OUT = HERE / "build" / "package"
CACHE = HERE / "build" / "cache"

# PySide6-Essentials parts Summit never loads: tools, headers, translations, unused Qt modules and QML styles
TRIM = [
    "*.exe", "include", "typesystems", "glue", "scripts", "metatypes", "translations", "examples", "doc",
    "Qt6Designer*", "Qt6Help*", "Qt6UiTools*", "Qt6Test*", "Qt6Sql*", "Qt6Xml*", "Qt6Concurrent*",
    "Qt6DBus*", "Qt6PrintSupport*", "Qt6OpenGLWidgets*", "Qt6QuickTest*", "Qt6QuickWidgets*",
    "QtDesigner*", "QtHelp*", "QtUiTools*", "QtTest*", "QtSql*", "QtXml*", "QtConcurrent*", "QtDBus*",
    "QtPrintSupport*", "QtOpenGLWidgets*", "QtQuickTest*", "QtQuickWidgets*",
    "qml/QtQuick/Controls/Material", "qml/QtQuick/Controls/Universal", "qml/QtQuick/Controls/Imagine",
    "qml/QtQuick/Controls/Windows",          # (Fusion stays: Windows 11's FluentWinUI3 style builds on it) "qml/QtQuick/Controls/designer",
    "qml/QtTest", "qml/QtQuick/VirtualKeyboard", "qml/QtQuick/Dialogs", "qml/QtQuick/LocalStorage",
    "plugins/sqldrivers", "plugins/designer", "plugins/qmltooling", "plugins/printsupport",
]

SITECUSTOMIZE = '''"""Started bare by Windows (the Store package has no launcher of its own): pythonw.exe runs Summit Wallpapers,
and python.exe under the name `wall` runs the wall command with the arguments given."""
import os
import sys

_args = sys.orig_argv[1:]
# In a terminal, Windows starts runtime/python.exe under the alias' own name, and that is what Python believes it is
_names = {os.path.basename(p).lower().removesuffix(".exe") for p in (sys.executable, sys.orig_argv[0])}


def _run(main, argv):
    # leaving from here: Python is still starting up, and sys.exit() would read as a failed start
    code = main(argv)
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:
            stream.flush()
    os._exit(code or 0)


if "pythonw" in _names and (not _args or _args[0] in ("random", "next", "settings")):     # the menu of its button
    from summit_wallpapers.start import main
    _run(main, ["Summit Wallpapers", *("--" + a for a in _args)])
# Everything typed after `wall` is for it, never a Python script to run. The one exception is wall's own helper, which
# it starts as `python -m summit_wallpapers.wall after-switch ...` and which finds its way without this. (Python answers
# its own options, like --help, before it gets here: `wall` and `wall help` are ours.)
if "wall" in _names and _args[:1] != ["-m"]:
    from summit_wallpapers.wall import main
    _run(main, _args)
'''

MANIFEST = '''<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
  xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
  xmlns:uap3="http://schemas.microsoft.com/appx/manifest/uap/windows10/3"
  xmlns:uap6="http://schemas.microsoft.com/appx/manifest/uap/windows10/6"
  xmlns:desktop="http://schemas.microsoft.com/appx/manifest/desktop/windows10"
  xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
  IgnorableNamespaces="uap uap3 uap6 desktop rescap">
  <Identity Name="{name}" Publisher="{publisher}" Version="{version}" ProcessorArchitecture="x64" />
  <Properties>
    <DisplayName>Summit Wallpapers</DisplayName>
    <PublisherDisplayName>{publisher_name}</PublisherDisplayName>
    <Logo>Assets\\StoreLogo.png</Logo>
  </Properties>
  <Dependencies>
    <TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.19041.0" MaxVersionTested="10.0.26100.0" />
  </Dependencies>
  <Resources>
    <Resource Language="en-us" />
  </Resources>
  <Applications>
    <Application Id="SummitWallpapers" Executable="runtime\\pythonw.exe" EntryPoint="Windows.FullTrustApplication">
      <uap:VisualElements DisplayName="Summit Wallpapers" BackgroundColor="transparent"
        Description="A glass wallpaper gallery in your notification area: your pictures and top-rated 4K photos from Wallhaven."
        Square150x150Logo="Assets\\Square150x150Logo.png" Square44x44Logo="Assets\\Square44x44Logo.png" />
      <Extensions>
        <desktop:Extension Category="windows.startupTask" Executable="runtime\\pythonw.exe" EntryPoint="Windows.FullTrustApplication">
          <desktop:StartupTask TaskId="SummitWallpapersStartup" Enabled="true" DisplayName="Summit Wallpapers" />
        </desktop:Extension>
        <uap3:Extension Category="windows.appExecutionAlias" Executable="runtime\\python.exe" EntryPoint="Windows.FullTrustApplication">
          <uap3:AppExecutionAlias>
            <desktop:ExecutionAlias Alias="wall.exe" />
          </uap3:AppExecutionAlias>
        </uap3:Extension>
      </Extensions>
    </Application>
  </Applications>
  <Extensions>
    <!-- where Qt's own plugins find Qt: an installed package does not search PATH -->
    <uap6:Extension Category="windows.loaderSearchPathOverride">
      <uap6:LoaderSearchPathOverride>
        <uap6:LoaderSearchPathEntry FolderPath="runtime\\Lib\\site-packages\\PySide6" />
      </uap6:LoaderSearchPathOverride>
    </uap6:Extension>
  </Extensions>
  <Capabilities>
    <Capability Name="internetClient" />
    <rescap:Capability Name="runFullTrust" />
  </Capabilities>
</Package>
'''


def manifest(name: str, publisher: str, publisher_name: str, version: str) -> str:
    return MANIFEST.format(name=name, publisher=publisher, publisher_name=publisher_name, version=version)


def package_version(version: str, revision: int) -> str:
    """Summit's version as the Store wants it: four numbers, the last one 0 (the Store keeps that for itself)."""
    major, minor, patch = (int(n) for n in (version.split(".") + ["0", "0"])[:3])
    return f"{major}.{minor}.{patch * 100 + revision}.0"


def fetch(url: str, dest: Path) -> Path:
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=120) as r:
            dest.write_bytes(r.read())
    return dest


def signature(path: Path) -> str:
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          f"(Get-AuthenticodeSignature -LiteralPath '{path}').Status"],
                         capture_output=True, text=True)
    return out.stdout.strip()


def audit(root: Path) -> None:
    """Every program file must be signed: Smart App Control blocks the unsigned ones outright."""
    binaries = [p for p in root.rglob("*") if p.suffix.lower() in (".exe", ".dll", ".pyd")]
    script = ("$bad = @(); foreach ($f in Get-Content -LiteralPath $args[0]) { "
              "if ((Get-AuthenticodeSignature -LiteralPath $f).Status -ne 'Valid') { $bad += $f } }; $bad")
    listing = CACHE / "binaries.txt"
    listing.write_text("\n".join(str(p) for p in binaries), encoding="utf-8")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", f"& {{ {script} }} '{listing}'"],
                         capture_output=True, text=True).stdout.split()
    if out:
        raise SystemExit("unsigned program files in the package:\n  " + "\n  ".join(out))
    print(f"  {len(binaries)} program files, all signed")


def logos(assets: Path) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication, QImage
    from summit_wallpapers import icons, taskbar
    QGuiApplication.instance() or QGuiApplication([])          # what QPixmap needs
    logo = QImage(str(icons.logo_path()))
    assets.mkdir(parents=True, exist_ok=True)
    for name, size in (("Square44x44Logo", 44), ("Square150x150Logo", 150), ("StoreLogo", 50)):
        logo.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(str(assets / f"{name}.png"))
        # Windows picks the exact size for the taskbar and Start from these, unplated (no tile behind)
        if name == "Square44x44Logo":
            for target in (16, 24, 32, 48, 256):
                img = logo.scaled(target, target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                img.save(str(assets / f"{name}.targetsize-{target}_altform-unplated.png"))
    for word, _text, glyph in taskbar.MENU:
        icons.menu_icon(glyph).save(str(assets / f"Menu-{word}.png"))


def build(name: str, publisher: str, publisher_name: str, out: Path = OUT) -> Path:
    import assemble
    from summit_wallpapers.version import VERSION

    if out.exists():
        shutil.rmtree(out)
    runtime, app = out / "runtime", out / "app"
    print("runtime: Python", PYTHON)
    embed = fetch(f"https://www.python.org/ftp/python/{PYTHON}/python-{PYTHON}-embed-amd64.zip",
                  CACHE / f"python-{PYTHON}-embed-amd64.zip")
    zipfile.ZipFile(embed).extractall(runtime)
    (runtime / "python313._pth").write_text("python313.zip\n.\nLib\\site-packages\n..\\app\nimport site\n",
                                            encoding="utf-8")
    print("runtime: PySide6-Essentials", PYSIDE)
    subprocess.run(["uv", "pip", "install", "--quiet", "--target", str(runtime / "Lib" / "site-packages"),
                    "--python-version", "3.13", "--python-platform", "x86_64-pc-windows-msvc", "--only-binary", ":all:",
                    f"PySide6-Essentials=={PYSIDE}"], check=True)
    pyside = runtime / "Lib" / "site-packages" / "PySide6"
    for pattern in TRIM:
        for p in pyside.glob(pattern):
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    for p in (runtime / "Lib" / "site-packages").rglob("*.pyi"):
        p.unlink()
    # the pyside6-*.exe console launchers an install drops beside the packages: unsigned, and never used
    shutil.rmtree(runtime / "Lib" / "site-packages" / "bin", ignore_errors=True)

    print("app: Summit Wallpapers", VERSION)
    shutil.copytree(HERE / "summit_wallpapers", app / "summit_wallpapers",
                    ignore=shutil.ignore_patterns("__pycache__", "qml"))
    assemble.stage(app / "summit_wallpapers" / "qml")
    # Settings and the log name the package, 1.3.302 say: two of the same Summit version must not look alike in a report
    version = package_version(VERSION, REVISION)
    (app / "summit_wallpapers" / "VERSION").write_text(version.removesuffix(".0") + "\n", encoding="utf-8")
    (app / "summit_wallpapers" / "BUILD").write_text("store\n", encoding="utf-8")
    assets = app / "summit_wallpapers" / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    from summit_wallpapers import icons
    shutil.copyfile(icons.logo_path(), assets / "summit-logo.png")
    (app / "sitecustomize.py").write_text(SITECUSTOMIZE, encoding="utf-8")

    logos(out / "Assets")
    (out / "AppxManifest.xml").write_text(manifest(name, publisher, publisher_name, version), encoding="utf-8")
    audit(out)
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(f"package contents: {out}  (version {version}, {size / 1048576:.0f} MB)")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    # Partner Center › Summit Wallpapers › Product identity (Store ID 9N8ZBZV65MTP)
    ap.add_argument("--name", default="MuhammadMuneeb.SummitWallpapers", help="Package/Identity/Name")
    ap.add_argument("--publisher", default="CN=CC58BB08-83A7-4C21-AA76-63D58F9264FB",
                    help="Package/Identity/Publisher (CN=...)")
    ap.add_argument("--publisher-name", default="Muhammad Muneeb", help="Package/Properties/PublisherDisplayName")
    ap.add_argument("--out", type=Path, default=OUT, help="the folder to build in (emptied first)")
    a = ap.parse_args()
    build(a.name, a.publisher, a.publisher_name, a.out.resolve())
