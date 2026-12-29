"""Stage the QML the Windows app runs, the way widgets/assemble.sh assembles the Plasma widget.

    python assemble.py [OUT]        stage into OUT (default: build/qml)
    uv run --with "PySide6-Addons==6.12.1" python assemble.py --shaders
                                    recompile the Windows shaders after editing one (qsb is in PySide6-Addons)

The gallery and its three looks are not copied into this folder: they are taken from the Plasma widget
(widgets-panel/wallpapers/contents/ui/{gallery,views}) every time, so a change made there reaches Windows at
the next build. In the staged copy their imports change: org.kde.kirigami, org.kde.plasma.components and
org.kde.plasma.extras become Summit.Kit, which provides the few types they use. Any other KDE import stops the
build, because it would mean the gallery started using something Windows does not have yet. FOR_WINDOWS lists the
few expressions that change with them.

Plasma's own gallery/Popup.qml stays behind; summit_wallpapers/qml/Popup.qml is its Windows counterpart.
Compiled shaders (.qsb) are committed next to their source, as the Plasma widget does; they hold the HLSL
variant Direct3D needs. Staging refuses a shader whose compiled copy is missing or older than its source.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent / "widgets-panel" / "wallpapers" / "contents" / "ui"
OWN = HERE / "summit_wallpapers" / "qml"
CACHE = HERE / "build" / "shader-cache"
SKIP = {Path("gallery/Popup.qml")}

KDE_IMPORT = re.compile(r"^import org\.kde\.(?:kirigami|plasma\.components|plasma\.extras)\b[^\n]*?\bas (\w+)[ \t]*$",
                        re.MULTILINE)
ANY_KDE_IMPORT = re.compile(r"^import org\.kde\.", re.MULTILINE)
FOR_WINDOWS = [
    # addresses made from paths: encoded, so that a # or a % in a picture's name stays part of it
    (re.compile(r'"file://" \+ ((?:\w+\.)*)current\b'), r"\1fileUrl(\1current)"),
    (re.compile(r'\.thumbs \+ (\w+) \+ "\.jpg"'), r'.thumbs + encodeURIComponent(\1) + ".jpg"'),
    # where the library is, in Windows' words
    (re.compile(r"~/Pictures/Wallpapers"), "Pictures › Wallpapers"),
]


def qsb_tool() -> Path:
    import PySide6
    tool = Path(PySide6.__file__).parent / "qsb.exe"
    if not tool.exists():
        raise SystemExit('assemble: Qt\'s shader compiler is in PySide6-Addons: run this with '
                         'uv run --with "PySide6-Addons==6.12.1" python assemble.py --shaders')
    return tool


def rewrite(path: Path, text: str) -> str:
    text = KDE_IMPORT.sub(lambda m: f"import Summit.Kit as {m.group(1)}", text)
    for linux, windows in FOR_WINDOWS:
        text = linux.sub(windows, text)
    if ANY_KDE_IMPORT.search(text):
        line = ANY_KDE_IMPORT.search(text).group(0)
        raise SystemExit(f"assemble: {path} imports a KDE module Summit.Kit does not provide ({line}...)")
    return text


def compile_shaders() -> None:
    """Each Windows shader (.frag) -> .frag.qsb, with every variant Qt Quick may need: HLSL for Direct3D,
    GLSL for OpenGL, MSL for Metal. The flags are the ones Qt documents for Qt Quick."""
    tool = qsb_tool()
    for frag in sorted(OWN.rglob("*.frag")):
        subprocess.run([str(tool), "--glsl", "100 es,120,150", "--hlsl", "50", "--msl", "12",
                        "-o", str(frag) + ".qsb", str(frag)], check=True)
        print(f"compiled {frag.relative_to(HERE)}.qsb")


def check_shaders(out: Path, sources: dict[Path, Path]) -> None:
    for frag in out.rglob("*.frag"):
        compiled = frag.with_name(frag.name + ".qsb")
        original = sources.get(frag, frag)
        if not compiled.exists():
            raise SystemExit(f"assemble: {original} has no compiled copy (.qsb); run assemble.py --shaders")
        source_qsb = original.with_name(original.name + ".qsb")
        if source_qsb.exists() and source_qsb.stat().st_mtime + 2 < original.stat().st_mtime:
            raise SystemExit(f"assemble: {original} changed after it was compiled; run assemble.py --shaders")


def stage(out: Path) -> Path:
    if not SHARED.is_dir():
        raise SystemExit(f"assemble: the Plasma gallery is missing ({SHARED})")
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(OWN, out, ignore=shutil.ignore_patterns("__pycache__"))
    sources = {out / f.relative_to(OWN): f for f in OWN.rglob("*.frag")}
    for sub in ("gallery", "views"):
        for src in sorted((SHARED / sub).rglob("*")):
            rel = src.relative_to(SHARED)
            if src.is_dir() or rel in SKIP:
                continue
            dest = out / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            if src.suffix == ".qml":
                dest.write_text(rewrite(rel, src.read_text(encoding="utf-8")), encoding="utf-8")
            else:
                shutil.copyfile(src, dest)
            if src.suffix == ".frag":
                sources[dest] = src
    check_shaders(out, sources)
    return out


if __name__ == "__main__":
    if "--shaders" in sys.argv:
        compile_shaders()
    else:
        target = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "build" / "qml"
        print(f"staged {stage(target)}")
