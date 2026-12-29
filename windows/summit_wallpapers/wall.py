"""wall: the wallpaper library behind Summit Wallpapers for Windows.

    wall next | prev | random        switch wallpaper (desktop and lock screen)
    wall daily                       a new top-rated photo from Wallhaven, added and used (the last 30 are kept)
    wall random --each-screen        a different picture on each screen
    wall set FILE [--screen N]       use this picture (on screen N alone; `wall screens` lists them)
    wall fav [off] [FILE]            favourite the picture on the desktop (or FILE): shuffles pick it 3 times
                                     as often, and the daily clean-up never deletes it
    wall hide [off] [FILE]           never show it again in a shuffle
    wall info [FILE]                 its page on Wallhaven or Alpha Coders, with the photographer
    wall current                     print the current picture
    wall list                        list the library
    wall fetch [-n N] [WORDS...]     download N more top-rated photographs from Wallhaven
                                     (default 6; WORDS narrow the search, e.g. "wall fetch -n 8 aurora")
    wall add [--use] ID [ID...]      download pictures (--use: switch to the last one). ID is a Wallhaven id, or the
                                     address of a picture on images.alphacoders.com
    wall thumbs [--sizes]            rebuild the gallery thumbnails (--sizes: and print how large each
                                     picture is)
    wall accent on | off | status    let the Windows accent colour follow the wallpaper, or stop
    wall accent [FILE]               pick the accent from the current (or given) picture once
    wall lock on | off | status      let the lock screen follow the desktop (on by default), or stop
    wall size                        print the resolution downloads are sized for, and your largest screen's

The library is the Wallpapers folder in your Pictures: drop any picture in there and it shows up in the gallery.

Resolution: only pictures at least as large as your largest screen are requested, and never less than 4K, so
the library stays sharp when you plug in a bigger monitor. Anything larger is scaled down to that on arrival.
Only safe-for-work results are requested, from Wallhaven's "General" category, plus "Anime" when you give search
words (wall fetch gojo); pictures whose tags say otherwise are left out.

This is the Windows port of the Plasma widget's `wall` (widgets-panel/wallpapers/contents/code/wall): the
library, Wallhaven and accent logic are the same; Windows does the rest, and Qt's QImage does the pictures.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import random
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

from PySide6.QtCore import QBuffer, QIODevice, QSize, Qt
from PySide6.QtGui import QImage, QImageReader, QImageWriter

from . import platform_win, sandbox
from .version import USER_AGENT

log = logging.getLogger("summit.wall")
QImageReader.setAllocationLimit(1024)          # MB; Qt's default (256) refuses panoramas bigger than about 8K

LOCAL = os.path.join(sandbox.local_data(os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")),
                     "Summit")
CONFIG = os.path.join(os.environ.get("APPDATA") or os.path.expanduser(r"~\AppData\Roaming"), "Summit")
LIB = os.path.join(platform_win.pictures_folder(), "Wallpapers")
THUMBS = os.path.join(LOCAL, "Cache", "wallpapers")
CONVERTED = os.path.join(LOCAL, "Cache", "converted")
STATE = os.path.join(LOCAL, "State", "wallpaper")
SETTINGS = os.path.join(CONFIG, "wallpapers.json")
ACCENT_BACKUP = os.path.join(CONFIG, "accent-before-summit.json")
EXTS = (".jpg", ".jpeg", ".jfif", ".png", ".webp", ".bmp")
WINDOWS_READS = (".jpg", ".jpeg", ".jfif", ".png", ".bmp")   # what Windows shows as a wallpaper without a codec
API = "https://wallhaven.cc/api/v1"
ALPHA_CODERS = re.compile(r"https://images\d*\.alphacoders\.com/\d+/(\d+)\.(?:jpe?g|png|webp)")   # one of its pictures
UA = {"User-Agent": USER_AGENT}
DEFAULT_QUERIES = ["mountains photography", "landscape night stars", "lake reflection mountains", "fog forest",
                   "aurora", "snow peak", "minimal landscape"]
DAILY = os.path.join(LOCAL, "State", "daily.json")       # the photos `wall daily` added, oldest first
DAILY_KEEP = 30                                         # older ones go, unless one is on the desktop
DEFAULTS = {"galleryStyle": 1, "accent": False, "lockScreen": True, "autoUpdate": True,
            "hotkey": "Win+Ctrl+W",      # the first free one of app.HOTKEYS, unless you choose one yourself
            "hotkeyChosen": False,
            # on in Summit unless you choose "windows" (follow Windows' Animation effects) or "off"
            "animations": "on",
            "eachScreen": False,          # Change automatically: a different picture on each screen
            "fullQuality": False,         # hand Windows a PNG, which it does not recompress
            "firstRun": True,
            "offerPin": True,             # the gallery offers a button on the taskbar, until that is answered
            "changeEvery": "never",       # never | hour | day | login
            "changeFrom": "library",      # library | discover (a new top-rated photo each time)
            "alphaCodersKey": "",         # your own key: Discover also searches Alpha Coders with it
            "lastChange": ""}             # ISO time of the last switch, so a schedule survives sleep and restarts


class WallError(Exception):
    """A failure to report in one sentence: printed by the CLI, shown as a toast by the app."""

    def __init__(self, message: str, code: int = 1):
        super().__init__(message)
        self.code = code


# ---- settings, shared by the app and the command line --------------------------------------------------------

def settings() -> dict:
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            saved = json.load(f)
    except (OSError, ValueError):
        saved = {}
    return {**DEFAULTS, **{k: v for k, v in saved.items() if k in DEFAULTS}}


_settings_lock = threading.Lock()


def save_settings(**changes) -> dict:
    with _settings_lock:                              # the app's threads read, change and write it in turn
        merged = {**settings(), **changes}
        _write_atomic(SETTINGS, json.dumps(merged, indent=2))
    return merged


def migrate() -> None:
    """Once, over the settings of a version that kept Full quality in the Windows registry."""
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            saved = json.load(f)
    except (OSError, ValueError):
        return                                        # nothing saved yet: a new installation
    if "fullQuality" not in saved:
        save_settings(fullQuality=platform_win.drop_jpeg_quality())


def _write_atomic(path: str, text: str) -> None:
    """Readers never see half a file: write beside it, then swap it in."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    part = f"{path}.{os.getpid()}.part"
    with open(part, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(part, path)


# ---- paths ------------------------------------------------------------------------------------------------------

def os_path(p: str) -> str:
    """Any form the gallery or a terminal hands over (file:///C:/x, /C:/x, C:/x, C:\\x) as a Windows path."""
    p = str(p).strip()
    if p.lower().startswith("file:"):
        p = urllib.parse.unquote(urllib.parse.urlparse(p).path)
    if len(p) > 2 and p[0] == "/" and p[2] == ":":
        p = p[1:]
    return os.path.abspath(os.path.expanduser(p))


def same_file(a: str, b: str) -> bool:
    return bool(a) and bool(b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def prepare_folders() -> None:
    """Make the library and the thumbnails' folder, before the gallery loads. On a new PC neither is there, and Qt's
    folder model then shows the folder the app was started in: System32, whose icons filled the library."""
    for folder in (LOCAL, THUMBS, LIB):
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as e:                          # Windows' ransomware protection can keep apps out of Pictures
            log.warning("could not make %s: %s", folder, e)


def library() -> list[str]:
    os.makedirs(LIB, exist_ok=True)
    return sorted((os.path.join(LIB, f) for f in os.listdir(LIB)
                   if f.lower().endswith(EXTS) and not f.startswith(".")), key=str.lower)


def _state() -> str:
    try:
        with open(STATE, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def current() -> str:
    """The picture on the desktop. Asked from Windows, so a change made in Settings counts too; a picture
    shown through a converted copy (WebP) is reported as its library original."""
    try:
        shown = platform_win.get_wallpaper()
    except OSError:
        shown = ""
    saved = _state()
    if shown and os.path.normcase(os.path.dirname(os.path.abspath(shown))) == os.path.normcase(CONVERTED):
        shown = saved
    if not shown:
        shown = saved
    return shown if shown and os.path.exists(shown) else ""


def largest_screen() -> tuple[int, int] | None:
    """The largest connected screen in real pixels; None when Windows does not say."""
    try:
        return max(platform_win.screen_modes(), key=lambda mode: mode[0] * mode[1], default=None)
    except OSError:
        return None


def target_size() -> tuple[int, int]:
    """The largest connected screen, but at least 4K."""
    w, h = largest_screen() or (0, 0)
    return (w, h) if w * h > 3840 * 2160 else (3840, 2160)


# ---- pictures (Qt's QImage: signed DLLs, and no GUI needed) -------------------------------------------------------

THUMB = (640, 360)      # sharp in the widest gallery on a 4K screen


def _read_image(path: str | None = None, data: bytes | None = None, at_least: tuple[int, int] | None = None) -> QImage:
    """Decode a picture, turned upright. With AT_LEAST, a JPEG is decoded straight to about that size (or
    twice it), which is many times faster than decoding it whole."""
    if data is not None:
        img = QImage.fromData(data)
        if img.isNull():
            raise WallError("not a picture Qt can read")
        return img
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    if at_least:
        full = reader.size()
        if full.isValid() and full.width() > 0 and full.height() > 0:
            shrink = min(full.width() / (at_least[0] * 2), full.height() / (at_least[1] * 2))
            if shrink > 1:
                reader.setScaledSize(QSize(math.ceil(full.width() / shrink), math.ceil(full.height() / shrink)))
    img = reader.read()
    if img.isNull():
        raise WallError(f"{os.path.basename(path)}: {reader.errorString()}")
    return img


def _cover(img: QImage, w: int, h: int) -> QImage:
    """Scaled to cover W x H, centre kept: what Windows' "Fill" and the gallery's tiles do."""
    big = img.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    return big.copy((big.width() - w) // 2, (big.height() - h) // 2, w, h)


def _shrink(img: QImage, w: int, h: int) -> QImage:
    """No larger than it takes to cover W x H; never enlarged."""
    scale = max(w / img.width(), h / img.height())
    if scale >= 1:
        return img
    return img.scaled(math.ceil(img.width() * scale), math.ceil(img.height() * scale), Qt.IgnoreAspectRatio,
                      Qt.SmoothTransformation)


def _save_jpeg(img: QImage, path: str, quality: int, progressive: bool = False) -> None:
    _save(img, path, b"jpg", lambda w: (w.setQuality(quality), w.setProgressiveScanWrite(progressive)))


def _save_png(img: QImage, path: str) -> None:
    _save(img, path, b"png", lambda w: w.setCompression(12))      # lightly: well under a second for a 4K picture


def _save(img: QImage, path: str, fmt: bytes, tune) -> None:
    """Encoded in memory, then written beside PATH and swapped in: the gallery may be reading it, and Windows
    will not rename a file that a Qt writer still holds open."""
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    writer = QImageWriter(buffer, fmt)
    tune(writer)
    if not writer.write(img.convertToFormat(QImage.Format_RGB32)):
        raise WallError(f"could not save {os.path.basename(path)}: {writer.errorString()}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    part = f"{path}.{os.getpid()}.part"
    with open(part, "wb") as f:
        f.write(bytes(buffer.data()))
    os.replace(part, path)


def thumb_path(path: str) -> str:
    return os.path.join(THUMBS, os.path.splitext(os.path.basename(path))[0] + ".jpg")


def make_thumb(path: str, force: bool = False) -> str:
    out = thumb_path(path)
    if not force and os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(path):
        if QImageReader(out).size() == QSize(*THUMB):  # one from an older version stays until it is replaced
            return out
    _save_jpeg(_cover(_read_image(path, at_least=THUMB), *THUMB), out, 88)
    return out


def _windows_copy(path: str) -> str:
    """A file Windows can show: JPEG, PNG and BMP as they are; anything else (WebP) through a JPEG copy."""
    if path.lower().endswith(WINDOWS_READS):
        return path
    return _copy_of(path, "jpg", ".jpg", lambda out: _save_jpeg(_read_image(path), out, 95))


def _desktop_copy(path: str) -> str:
    """The file to hand Windows for the desktop. Windows shows a copy of its own: shrunk to the screen and saved as a
    JPEG at about 85 %, which blurs fine detail and puts bands in skies. A PNG stays a PNG. So with Full quality on,
    Windows gets a PNG, already made for the largest screen so that it has nothing left to shrink either."""
    if not settings()["fullQuality"] or path.lower().endswith(".png"):
        return _windows_copy(path)
    try:
        modes = platform_win.screen_modes()
    except OSError:
        modes = []
    w, h = max((m[0] for m in modes), default=3840), max((m[1] for m in modes), default=2160)
    return _copy_of(path, f"png {w}x{h}", ".png",
                    lambda out: _save_png(_shrink(_read_image(path, at_least=(w, h)), w, h), out))


def _copy_of(path: str, kind: str, ext: str, make) -> str:
    """The copy of this KIND of PATH in the cache; MAKE(file) makes it when it is not there yet."""
    st = os.stat(path)
    key = hashlib.sha1(f"{path}|{st.st_size}|{int(st.st_mtime)}|{kind}".encode()).hexdigest()[:12]
    out = os.path.join(CONVERTED, f"{os.path.splitext(os.path.basename(path))[0]}-{key}{ext}")
    if not os.path.exists(out):
        make(out)
        _drop_old_copies(out)
    return out


def _drop_old_copies(new: str) -> None:
    """Copies no screen shows any more go, but not those of the last minute: scrolling back stays instant."""
    try:
        keep = {os.path.normcase(os.path.abspath(p)) for p in [new, *platform_win.wallpapers()] if p}
    except OSError:
        return                                        # not knowing which are in use, keep them all
    for name in os.listdir(CONVERTED):
        full = os.path.join(CONVERTED, name)
        try:
            if os.path.normcase(os.path.abspath(full)) not in keep and time.time() - os.path.getmtime(full) > 60:
                os.remove(full)
        except OSError:
            pass


# ---- accent colour from the wallpaper -------------------------------------------------------------------------
# Done in OKLab, a colour space where equal distances look equally different, so "most vivid" and
# "same lightness" mean what the eye sees:
#   1. the photo is sampled (about 2,500 pixels) and grouped into 12 colours with k-means;
#   2. each group is scored like Android's "Material You" seed colour: how much of the picture has that hue
#      (pixels within 20 degrees) and how colourful it is, ignoring greys and specks;
#   3. the winning hue becomes a family of colours at fixed lightness levels, each checked for contrast
#      against the Windows interface (WCAG ratios) and pulled back into the sRGB range.
# Identical to the Plasma widget's; only the interface colours and the 8-shade Windows palette are new.

def _lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gam(c):
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _to_oklab(r, g, b):
    r, g, b = _lin(r / 255), _lin(g / 255), _lin(b / 255)
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def _oklab_to_lin(L, a, b):
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
            -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
            -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)


def _oklch_hex(L, C, h):
    """OKLCH to hex; chroma is reduced until the colour fits in sRGB (keeps hue and lightness)."""
    lo, hi = 0.0, C
    for _ in range(24):
        c = hi if lo == hi else (lo + hi) / 2
        rgb = _oklab_to_lin(L, c * math.cos(h), c * math.sin(h))
        if all(-1e-4 <= v <= 1 + 1e-4 for v in rgb):
            lo = c
            if c == hi:
                break
        else:
            hi = c
    rgb = _oklab_to_lin(L, lo * math.cos(h), lo * math.sin(h))
    return "#%02x%02x%02x" % tuple(round(max(0, min(1, _gam(max(0, v)))) * 255) for v in rgb)


def _contrast(x, y):
    def lum(hx):
        r, g, b = (_lin(int(hx[i:i + 2], 16) / 255) for i in (1, 3, 5))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    a, b = sorted((lum(x), lum(y)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def _lightness(hx: str) -> float:
    return _to_oklab(*(int(hx[i:i + 2], 16) for i in (1, 3, 5)))[0]


def _pixels(img: QImage) -> list[tuple[int, int, int]]:
    img = img.convertToFormat(QImage.Format_RGB888)
    raw, stride, w = bytes(img.constBits()), img.bytesPerLine(), img.width()
    return [tuple(raw[y * stride + x * 3:y * stride + x * 3 + 3]) for y in range(img.height()) for x in range(w)]


def pick_seed(path):
    """(hue in radians, chroma) of the photograph's character colour, or None for a grey picture."""
    img = _read_image(path, at_least=(160, 90)).scaled(64, 40, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    lab = [_to_oklab(*p) for p in _pixels(img)]
    rnd = random.Random(7)
    # k-means++ seeding, then 10 rounds
    cents = [lab[rnd.randrange(len(lab))]]
    while len(cents) < 12:
        d = [min((p[0]-c[0])**2 + (p[1]-c[1])**2 + (p[2]-c[2])**2 for c in cents) for p in lab]
        t, acc = rnd.random() * sum(d), 0.0
        for p, w in zip(lab, d):
            acc += w
            if acc >= t:
                cents.append(p)
                break
    for _ in range(10):
        groups = [[] for _ in cents]
        for p in lab:
            k = min(range(len(cents)), key=lambda i: (p[0]-cents[i][0])**2 + (p[1]-cents[i][1])**2 + (p[2]-cents[i][2])**2)
            groups[k].append(p)
        cents = [tuple(sum(v[i] for v in g) / len(g) for i in range(3)) if g else c for g, c in zip(groups, cents)]
    n = len(lab)
    hues = [(math.atan2(b, a), math.hypot(a, b)) for _, a, b in lab]
    best, best_score, muted = None, -1e9, None
    for c, g in zip(cents, groups):
        if not g:
            continue
        L, a, b = c
        C, h = math.hypot(a, b), math.atan2(b, a)
        share = len(g) / n
        if C >= 0.02 and share >= 0.03 and (muted is None or C * share > muted[2]):
            muted = (h, C, C * share)
        if C < 0.045 or share < 0.01 or L < 0.18:          # greys, specks, near-black
            continue
        near = sum(1 for hh, cc in hues if cc > 0.03 and abs((hh - h + math.pi) % (2 * math.pi) - math.pi) < math.radians(20)) / n
        cam = C * 370                                          # roughly Material's chroma units
        score = near * 70 + (cam - 48) * (0.3 if cam >= 48 else 0.1)
        if score > best_score:
            best, best_score = (h, C), score
    if best:
        return best
    return (muted[0], 0.05) if muted else None


def _hue_chroma(seed) -> tuple[float, float]:
    if seed is None:
        return 3.30, 0.115                                    # Summit teal, for grey photographs
    h, C = seed
    return h, (min(max(C, 0.10), 0.16) if C >= 0.045 else C)  # vivid but not neon; grey photos stay muted


def accent_family(path, ui, seed=None):
    """accent: the colour controls are filled with; tint and soft as on Plasma. `ui` is (window, text, text on
    the accent) of the interface the accent has to work in. All share the photograph's hue."""
    bg, text, sel_text = ui
    dark = _contrast(bg, "#000000") < _contrast(bg, "#ffffff")
    h, C = _hue_chroma(pick_seed(path) if seed is None else seed)
    # accent: text on it must stay readable (4.5:1, WCAG AA), and it must stand out from the window (6:1 when
    # it can be light, as in dark mode; else the 3:1 WCAG asks of controls). Of the lightness levels that pass
    # both, the one nearest to what suits the mode is used.
    sel_dark = _contrast(sel_text, "#000000") < _contrast(sel_text, "#ffffff")
    need = 6.0 if (dark and sel_dark) else 3.0
    prefer = 0.74 if (dark and sel_dark) else (0.58 if dark else 0.52)
    levels = [round(0.25 + k * 0.01, 2) for k in range(71)]
    scored = []
    for L in levels:
        c = _oklch_hex(L, C, h)
        a, b = _contrast(c, sel_text), _contrast(c, bg)
        scored.append((a >= 4.5 and b >= need, -abs(L - prefer), min(a / 4.5, b / need), c))
    good = [x for x in scored if x[0]]
    acc = max(good, key=lambda x: x[1])[3] if good else max(scored, key=lambda x: x[2])[3]
    Lt = 0.35
    tint = _oklch_hex(Lt, min(0.07, C * 0.5), h)
    while _contrast(tint, text) < 8.0 and Lt > 0.22:
        Lt -= 0.01
        tint = _oklch_hex(Lt, min(0.07, C * 0.5), h)
    soft = _oklch_hex(0.88, min(0.09, C * 0.6), h)
    return {"accent": acc, "tint": tint, "soft": soft}


# Windows 11's own palettes sit at about these OKLab lightness steps around the base accent.
SHADE_STEPS = {"light3": 0.33, "light2": 0.22, "light1": 0.08, "accent": 0.0, "dark1": -0.07, "dark2": -0.18,
               "dark3": -0.30}


def windows_ui(dark: bool) -> tuple[str, str, str]:
    """Window background, text, and text on an accent-filled control, as Windows 11 draws them."""
    return ("#202020", "#ffffff", "#000000") if dark else ("#f3f3f3", "#1b1b1b", "#ffffff")


def windows_shades(path, dark: bool | None = None) -> dict[str, str]:
    """The 7 accent shades Windows uses. The one Windows fills controls with in the current mode (Light2 in
    dark mode, Dark1 in light) is exactly Summit's contrast-checked pick; the rest step around it in the same
    hue, as Windows' own palettes do."""
    dark = platform_win.apps_dark() if dark is None else dark
    seed = pick_seed(path)
    pick = accent_family(path, windows_ui(dark), seed)["accent"]
    h, C = _hue_chroma(seed)
    shown = "light2" if dark else "dark1"
    base = _lightness(pick) - SHADE_STEPS[shown]
    shades = {name: _oklch_hex(min(0.97, max(0.12, base + step)), C, h) for name, step in SHADE_STEPS.items()}
    shades[shown] = pick
    return shades


def accent_on() -> bool:
    return bool(settings()["accent"])


def apply_accent(path: str) -> str:
    """Make the picture's colour the Windows accent. The accent as it was before Summit first touched it is
    kept, so `wall accent off` can put it back exactly."""
    if not platform_win.can_set_accent():
        raise WallError("the Microsoft Store version can set the accent colour from Windows 11 24H2 on")
    if not os.path.exists(ACCENT_BACKUP):
        _write_atomic(ACCENT_BACKUP, json.dumps({"auto": platform_win.auto_accent(),
                                                 "state": platform_win.accent_state()}, indent=2))
    dark = platform_win.apps_dark()
    shades = windows_shades(path, dark)
    platform_win.write_accent(shades)
    return shades["light2" if dark else "dark1"]


def reset_accent() -> str:
    """The accent as it was before Summit: Windows' automatic pick from the picture in use, or the colour
    chosen in Settings."""
    try:
        with open(ACCENT_BACKUP, encoding="utf-8") as f:
            saved = json.load(f)
    except (OSError, ValueError):
        saved = None
    if saved:
        platform_win.restore_accent_state(saved["state"])
        if saved.get("auto"):
            # Windows picks its automatic accent when the wallpaper is set: set this one again, so the
            # colour comes from the picture in use, not the one from before Summit
            path = current()
            if path:
                platform_win.set_wallpaper(_desktop_copy(path))
        os.remove(ACCENT_BACKUP)
    return platform_win.accent_palette()["light2" if platform_win.apps_dark() else "dark1"]


# ---- switching ------------------------------------------------------------------------------------------------

def after_switch(path: str) -> None:
    """The slower part of a switch, run in the background: the lock screen and the accent."""
    s = settings()
    if s["lockScreen"]:
        try:
            from .lockscreen import set_lock_screen
            set_lock_screen(_windows_copy(path))
        except Exception as e:                        # the desktop switch stands even if this fails
            log.warning("lock screen: %s", e)
    if s["accent"] and platform_win.can_set_accent():
        try:
            apply_accent(path)
        except Exception as e:
            log.warning("accent: %s", e)


def _spawn_after_switch(path: str) -> None:
    """From a terminal the switch returns at once; the lock screen and accent follow in a detached process."""
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    if getattr(sys, "frozen", False):
        argv = [sys.executable, "after-switch", path]
    else:
        argv = [sys.executable, "-m", "summit_wallpapers.wall", "after-switch", path]
    subprocess.Popen(argv, creationflags=flags, close_fds=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Switched(str):
    """The path now on the desktop, whether Windows Spotlight was turned off to show it, and the screen it went
    to (None: all of them). Only a change to the main screen moves the lock screen and the accent."""
    spotlight_was_on = False
    screen = None

    @property
    def main(self) -> bool:
        return self.screen in (None, 0)


def screens() -> list[str]:
    """The connected screens' device ids, the main screen first, then left to right (Screen 1, 2, ...)."""
    try:
        return platform_win.screens()
    except OSError:
        return []


def apply(path: str, background: bool = True, screen: int | None = None) -> Switched:
    """PATH on the desktop now: on every screen, or on SCREEN alone (0 is the main one). BACKGROUND: the lock
    screen and accent follow in a detached process (the app passes False and runs them itself, after the last
    of several quick switches)."""
    path = os_path(path)
    if not os.path.isfile(path):
        raise WallError(f"no such picture: {path}")
    monitor = None
    if screen is not None:
        ids = screens()
        if not 0 <= screen < len(ids):
            raise WallError(f"there is no screen {screen + 1}; there are {len(ids)}")
        monitor = ids[screen]
    shown = _desktop_copy(path)
    spotlight = platform_win.spotlight_enabled()      # asked first: setting a picture turns half of it off
    try:
        if monitor is None:
            platform_win.set_wallpaper(shown)
        else:
            platform_win.set_wallpaper(shown, monitor)
    except OSError as e:
        raise WallError(f"Windows did not take the wallpaper: {e.strerror or e}") from e
    platform_win.picture_mode()
    result = Switched(path)
    result.spotlight_was_on = spotlight
    result.screen = screen
    if result.main:
        _write_atomic(STATE, path + "\n")
        if background and (settings()["lockScreen"] or settings()["accent"]):
            _spawn_after_switch(path)
    return result


def step(delta: int, background: bool = True) -> Switched:
    lib = library()
    if not lib:
        raise WallError("the library is empty; try: wall fetch")
    cur = current()
    i = next((k for k, p in enumerate(lib) if same_file(p, cur)), -1 if delta > 0 else 0)
    return apply(lib[(i + delta) % len(lib)], background)


def _shuffle_pool(exclude: str = "") -> tuple[list[str], list[int]]:
    """The pictures a shuffle may pick, and how likely each is: never one you hid, a favourite three times as
    often as the rest."""
    m = marks()
    pool = [p for p in library() if not same_file(p, exclude) and os.path.basename(p).lower() not in m["hidden"]]
    if not pool:
        raise WallError("the library is empty; try: wall fetch" if not library()
                        else "every other picture is hidden; show some again with: wall hide off FILE")
    return pool, [3 if os.path.basename(p).lower() in m["favourites"] else 1 for p in pool]


def pick_random(background: bool = True) -> Switched:
    pool, weights = _shuffle_pool(current())
    return apply(random.choices(pool, weights)[0], background)


def random_each_screen(background: bool = True) -> Switched:
    """A different picture on each screen; with one screen, the same as pick_random."""
    ids = screens()
    if len(ids) < 2:
        return pick_random(background)
    pool, weights = _shuffle_pool(current())
    chosen = []
    while pool and len(chosen) < len(ids):
        pick = random.choices(range(len(pool)), weights)[0]
        chosen.append(pool.pop(pick))
        weights.pop(pick)
    main = None
    for screen, path in enumerate(chosen):
        done = apply(path, background, screen)
        main = main or done
    return main


# ---- favourites and pictures you never want again ---------------------------------------------------------------

MARKS = os.path.join(LOCAL, "State", "marks.json")
MARK_KINDS = ("favourites", "hidden")


def marks() -> dict[str, list[str]]:
    """File names (lower case) you favourited or hid; a picture is at most one of the two."""
    try:
        with open(MARKS, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    return {kind: [str(n).lower() for n in data.get(kind, [])] for kind in MARK_KINDS}


def set_mark(path: str, kind: str, on: bool) -> bool:
    name = os.path.basename(path).lower()
    with _settings_lock:
        m = marks()
        for k in MARK_KINDS:
            m[k] = [n for n in m[k] if n != name]
        if on:
            m[kind].append(name)
        _write_atomic(MARKS, json.dumps(m, indent=1))
    return on


def is_marked(path: str, kind: str) -> bool:
    return bool(path) and os.path.basename(path).lower() in marks()[kind]


def photo_page(path: str) -> str:
    """The photo's page on the web (its photographer, tags and licence notes), or "" for your own pictures."""
    m = re.match(r"(wallhaven|alphacoders)-([a-z0-9]+)\.[a-z]+$", os.path.basename(path or "").lower())
    pages = {"wallhaven": "https://wallhaven.cc/w/", "alphacoders": "https://wall.alphacoders.com/big.php?i="}
    return pages[m.group(1)] + m.group(2) if m else ""


# ---- Wallhaven ------------------------------------------------------------------------------------------------

def get(url: str, binary: bool = False, tries: int = 4, timeout: int = 60):
    for a in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                data = r.read()
            return data if binary else json.loads(data)
        except Exception as e:                        # slow, flaky link: back off and try again
            if a == tries - 1:
                log.warning("gave up on %s: %s", url.split("?")[0], type(e).__name__)
                return None
            time.sleep(4 + 4 * a)


def download(name: str, url: str, size=None, replace: bool = False, say=print) -> str | None:
    """Saves the picture at URL as NAME.jpg in the library, no larger than needed. Returns its path or None."""
    out = os.path.join(LIB, f"{name}.jpg")
    if os.path.exists(out) and not replace:
        return out if size == "existing-ok" else None
    if not isinstance(size, tuple):
        size = target_size()
    data = get(url, binary=True)
    if not data:
        return None
    try:
        img = _read_image(data=data)
    except WallError:
        say(f"  {name}: not a readable picture")
        return None
    w, h = img.width(), img.height()
    os.makedirs(LIB, exist_ok=True)
    # Shrink only when the picture is larger than needed, and then only until it still covers the target in
    # both directions. A JPEG that already fits is saved byte for byte: no wait, no loss.
    scale = max(size[0] / w, size[1] / h)
    if data[:3] == b"\xff\xd8\xff" and scale >= 1:
        with open(out + ".part", "wb") as f:
            f.write(data)
        os.replace(out + ".part", out)
    else:
        if scale < 1:
            img = img.scaled(max(size[0], round(w * scale)), max(size[1], round(h * scale)),
                             Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        _save_jpeg(img, out, 92, progressive=True)
        w, h = img.width(), img.height()
    make_thumb(out, force=True)
    say(f"  + {os.path.basename(out)}  {w}x{h}")
    return out


# Every search leaves these tags out: "safe for work" is set by hand on Wallhaven, and pin-ups slip through it.
# The gallery has the same list; its gallery/search.js says how it was chosen.
UNWANTED = """ecchi, hentai, erotic, suggestive, nude, topless, lingerie, underwear, panties, bra, bikini,
    swimwear, swimsuit, cleavage, boobs, breasts, underboob, sideboob, ass, upskirt, thighs, bunny suit,
    see-through clothing, skimpy clothes, bent over, spread legs, foot sole, toes, foot fetishism, loli, bondage,
    gore"""
# A picture that nobody chose has to be beyond doubt, and with 70,000 to pick from that costs nothing.
UNCHOSEN = """thigh-highs, stockings, pantyhose, zettai ryouiki, garter, fishnet, leotard, bunny girl, miniskirt,
    short shorts, bare shoulders, midriff, belly, armpits, feet, barefoot, tight clothing, lying"""


def without(tags):
    return " ".join(f"-{w}" if w.isalnum() else f'-"{w}"' for w in re.split(r",\s+", tags))


CLEAN = without(UNWANTED)
SPOTLESS = f"{CLEAN} {without(UNCHOSEN)}"


def fetch(n: int, words: list[str], say=print) -> int:
    size = target_size()
    have = {os.path.basename(p).lower() for p in library()}
    queries = [" ".join(words)] if words else random.sample(DEFAULT_QUERIES, len(DEFAULT_QUERIES))
    got = 0
    for q in queries:
        for page in range(1, 11):
            if got >= n:
                return got
            d = get(f"{API}/search?" + urllib.parse.urlencode({
                "q": f"{q} {CLEAN if words else SPOTLESS}", "categories": "110" if words else "100", "purity": "100",
                "atleast": f"{size[0]}x{size[1]}", "ratios": "landscape", "sorting": "favorites", "order": "desc",
                "page": page}))
            if not d or not d.get("data"):
                break
            for item in d["data"]:
                if got >= n:
                    return got
                if f"wallhaven-{item['id']}.jpg" in have:
                    continue
                if download(f"wallhaven-{item['id']}", item["path"], size, say=say):
                    got += 1
                    have.add(f"wallhaven-{item['id']}.jpg")
            time.sleep(1.5)
    return got


def _remember_daily(path: str) -> None:
    """Note a photo `daily` added; past DAILY_KEEP, delete the oldest it added (never the one in use, never one
    you put in the library yourself)."""
    try:
        with open(DAILY, encoding="utf-8") as f:
            names = [n for n in json.load(f) if isinstance(n, str)]
    except (OSError, ValueError):
        names = []
    names = [n for n in names if n != os.path.basename(path)] + [os.path.basename(path)]
    cur, excess, kept = current(), len(names) - DAILY_KEEP, []
    favourites = marks()["favourites"]
    for name in names:                                # oldest first
        victim = os.path.join(LIB, name)
        if name.lower() in favourites:                # a favourite is yours now: off the daily list for good
            excess -= 1
            continue
        if excess > 0 and not same_file(victim, cur):
            excess -= 1
            for f in (victim, thumb_path(victim)):
                try:
                    os.remove(f)
                except OSError:
                    pass
        else:
            kept.append(name)
    _write_atomic(DAILY, json.dumps(kept, indent=1))


def daily(background: bool = True, say=print) -> Switched:
    """A new photo for today: the best-rated recent Wallhaven picture that is not in the library yet, at your
    screen's resolution. What `Change automatically › New photos from Discover` runs."""
    size = target_size()
    have = {os.path.basename(p).lower() for p in library()}
    for top_range in ("1d", "3d", "1w", "1M"):
        for page in (1, 2):
            d = get(f"{API}/search?" + urllib.parse.urlencode({
                "q": SPOTLESS, "categories": "100", "purity": "100", "atleast": f"{size[0]}x{size[1]}",
                "ratios": "16x9,16x10", "sorting": "toplist", "topRange": top_range, "page": page}), tries=2, timeout=30)
            if not d or not d.get("data"):
                break
            for item in d["data"]:
                if f"wallhaven-{item['id']}.jpg" in have:
                    continue
                path = download(f"wallhaven-{item['id']}", item["path"], size, say=say)
                if path:
                    _remember_daily(path)
                    return apply(path, background)
    raise WallError("no new photo could be fetched; it will try again later")


def add(ids: list[str], use: bool = False, replace: bool = False, background: bool = True, say=print,
        screen: int | None = None):
    """Download pictures by Wallhaven id or Alpha Coders address. Returns (how many were new, the last one's path
    or None)."""
    size, n, last = target_size(), 0, None
    for wid in ids:
        alpha = ALPHA_CODERS.fullmatch(wid)
        name = f"alphacoders-{alpha[1]}" if alpha else f"wallhaven-{wid}"
        have = os.path.join(LIB, name + ".jpg")
        if os.path.exists(have) and not replace:
            last = have
            continue
        url = wid if alpha else None
        if not alpha:
            d = get(f"{API}/w/{urllib.parse.quote(wid)}", tries=3)
            if d and d.get("data") and d["data"].get("purity") == "sfw":
                url = d["data"]["path"]
        p = download(name, url, size, replace, say=say) if url else None
        if p:
            n, last = n + 1, p
    if use and last:
        last = apply(last, background, screen)
    return n, last


# ---- the command line -----------------------------------------------------------------------------------------

def _complain(message: str) -> None:
    print(f"wall: {message}", file=sys.stderr)


def _screen_arg(argv: list[str]) -> int | None:
    """--screen N (1 is the main screen) as an index, or None for every screen."""
    if "--screen" not in argv:
        return None
    try:
        return int(argv[argv.index("--screen") + 1]) - 1
    except (IndexError, ValueError):
        raise WallError("--screen takes a number: 1 is the main screen")


def run(argv: list[str], say=print, background: bool = True, complain=_complain) -> int:
    """Run one command; SAY receives each line of output, COMPLAIN the reason it failed. Returns the exit code."""
    cmd = argv[0] if argv else "help"
    try:
        if cmd in ("next", "prev"):
            say(step(+1 if cmd == "next" else -1, background))
        elif cmd == "random":
            say(random_each_screen(background) if "--each-screen" in argv else pick_random(background))
        elif cmd == "daily":
            say(daily(background, say=say))
        elif cmd == "set" and len(argv) > 1:
            say(apply(argv[1], background, _screen_arg(argv)))
        elif cmd == "screens":
            for n, mid in enumerate(screens(), 1):
                say(f"{n}  {mid}" + ("  (main)" if n == 1 else ""))
        elif cmd in ("fav", "hide"):
            kind = "favourites" if cmd == "fav" else "hidden"
            rest = [a for a in argv[1:] if a not in ("on", "off")]
            path = os_path(rest[0]) if rest else current()
            if not path:
                raise WallError("no picture given, and none on the desktop")
            set_mark(path, kind, "off" not in argv[1:])
            say(f"{os.path.basename(path)}: " + ("favourite" if is_marked(path, "favourites") else
                                                   "hidden" if is_marked(path, "hidden") else "neither"))
        elif cmd == "info":
            path = os_path(argv[1]) if len(argv) > 1 else current()
            say(path)
            say(photo_page(path) or "your own picture (not from Discover)")
        elif cmd == "current":
            say(current())
        elif cmd == "list":
            cur = current()
            for p in library():
                say(("* " if same_file(p, cur) else "  ") + p)
        elif cmd == "after-switch" and len(argv) > 1:
            after_switch(os_path(argv[1]))
        elif cmd == "accent":
            sub = argv[1] if len(argv) > 1 else "now"
            if sub == "status":
                say("on" if accent_on() else "off")
            elif sub == "off":
                save_settings(accent=False)
                say(reset_accent())
            else:
                if sub == "on":
                    save_settings(accent=True)
                path = os_path(argv[2]) if sub == "now" and len(argv) > 2 else (
                    os_path(sub) if sub not in ("on", "now") else current())
                if not path or not os.path.isfile(path):
                    raise WallError("no current wallpaper to take the colour from")
                say(apply_accent(path))
        elif cmd == "lock":
            sub = argv[1] if len(argv) > 1 else "status"
            if sub in ("on", "off"):
                save_settings(lockScreen=sub == "on")
                if sub == "on" and current():
                    from .lockscreen import set_lock_screen
                    set_lock_screen(_windows_copy(current()))
            say("on" if settings()["lockScreen"] else "off")
        elif cmd == "thumbs":
            pics = library()
            for p in pics:
                try:
                    make_thumb(p, force="--force" in argv)
                    if "--sizes" in argv:
                        size = QImageReader(p).size()             # reads its first bytes only
                        if size.isValid():
                            say(f"{size.width()}x{size.height()} {os.path.basename(p)}")
                except (OSError, WallError) as e:     # one bad picture must not stop the rest
                    log.warning("%s: %s", os.path.basename(p), e)
            say(f"{len(pics)} thumbnails in {THUMBS}")
        elif cmd == "add" and len(argv) > 1:
            screen = _screen_arg(argv)
            ids = [a for a in argv[1:] if not a.startswith("--") and not (screen is not None and a == str(screen + 1))]
            n, last = add(ids, use="--use" in argv, replace="--replace" in argv, background=background, say=say,
                          screen=screen)
            say(f"added {n}")
            if "--use" in argv and last:
                say(last)
        elif cmd == "size":
            own = largest_screen()
            say("%dx%d" % target_size() + (" (largest screen %dx%d)" % own if own else ""))
        elif cmd == "fetch":
            n, words, args = 6, [], argv[1:]
            while args:
                a = args.pop(0)
                if a == "-n" and args:
                    n = max(1, min(40, int(args.pop(0))))
                else:
                    words.append(a)
            say(f"added {fetch(n, words, say=say)}")
        else:
            say(__doc__.strip())
            return 0 if cmd in ("help", "-h", "--help") else 2
        return 0
    except WallError as e:
        complain(str(e))
        return e.code
    except OSError as e:                              # a file or the network failed in a way not foreseen above
        complain(f"{e.strerror or e}" + (f": {e.filename}" if e.filename else ""))
        return 1


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.WARNING, format="wall: %(message)s")
    return run(sys.argv[1:] if argv is None else argv)


if __name__ == "__main__":
    sys.exit(main())
