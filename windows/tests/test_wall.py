"""The wall library's own logic: paths, the library, switching, pictures, downloads, accent colours, settings."""
import os
import re
from pathlib import Path

import pytest
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QColor, QImage, QImageReader

from conftest import picture
from summit_wallpapers import platform_win, wall
from summit_wallpapers.backend import url_path


# ---- paths ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("given", ["/C:/Users/me/a b.jpg", "C:/Users/me/a b.jpg", "file:///C:/Users/me/a%20b.jpg",
                                   "C:\\Users\\me\\a b.jpg"])
def test_every_path_form_becomes_a_windows_path(given):
    assert wall.os_path(given) == "C:\\Users\\me\\a b.jpg"


def test_gallery_paths_round_trip():
    original = "C:\\Users\\me\\Pictures\\Wallpapers\\wallhaven-abc.jpg"
    assert url_path(original) == "/C:/Users/me/Pictures/Wallpapers/wallhaven-abc.jpg"
    assert wall.os_path(url_path(original)) == original
    assert url_path("c" + original[1:]) == url_path(original)


# ---- the library and switching ------------------------------------------------------------------------------------

def test_library_lists_pictures_only(lib):
    folder, _ = lib
    for name in ("b.PNG", "a.jpg", "c.webp", "notes.txt", ".hidden.jpg"):
        (folder / name).write_bytes(b"x")
    assert [os.path.basename(p) for p in wall.library()] == ["a.jpg", "b.PNG", "c.webp"]


def test_step_goes_round_and_random_never_repeats(lib):
    folder, shown = lib
    pics = [picture(folder / f"{n}.jpg") for n in "abc"]
    wall.apply(pics[0], background=False)
    assert wall.step(+1, background=False) == pics[1]
    assert wall.step(+1, background=False) == pics[2]
    assert wall.step(+1, background=False) == pics[0]          # wraps round
    assert wall.step(-1, background=False) == pics[2]
    for _ in range(20):
        before = wall.current()
        assert not wall.same_file(wall.pick_random(background=False), before)
    assert shown and all(os.path.isfile(p) for p in shown)


def test_step_from_a_picture_outside_the_library(lib, tmp_path):
    folder, _ = lib
    pics = [picture(folder / f"{n}.jpg") for n in "ab"]
    wall.apply(picture(tmp_path / "elsewhere.jpg"), background=False)
    assert wall.step(+1, background=False) == pics[0]
    wall.apply(picture(tmp_path / "elsewhere.jpg"), background=False)
    assert wall.step(-1, background=False) == pics[1]


def test_an_empty_library_says_what_to_do(lib):
    with pytest.raises(wall.WallError, match="library is empty"):
        wall.step(+1, background=False)
    lines, errors = [], []
    assert wall.run(["next"], say=lines.append, complain=errors.append) == 1
    assert errors == ["the library is empty; try: wall fetch"]


def test_webp_is_shown_through_a_jpeg_copy_and_reported_as_itself(lib):
    folder, shown = lib
    original = picture(folder / "photo.webp", fmt="WEBP")
    wall.apply(original, background=False)
    assert shown[-1].endswith(".jpg") and os.path.dirname(shown[-1]) == wall.CONVERTED
    assert wall.same_file(wall.current(), original)


# ---- Full quality: Windows recompresses every wallpaper but a PNG ------------------------------------------------

@pytest.mark.parametrize("name, fmt, size, gets", [
    ("4k.jpg", None, (3840, 2160), (1920, 1080)),       # made for the screen (1920 x 1080 in these tests)
    ("wide.jpg", None, (3840, 1600), (2592, 1080)),     # still covers it, so there is something to crop
    ("small.jpg", None, (1600, 900), (1600, 900)),      # never enlarged
    ("photo.webp", "WEBP", (2400, 1350), (1920, 1080)),
])
def test_full_quality_hands_windows_a_png_for_the_screen(lib, name, fmt, size, gets):
    folder, shown = lib
    original = picture(folder / name, *size, fmt=fmt)
    wall.save_settings(fullQuality=True)
    wall.apply(original, background=False)
    given = QImageReader(shown[-1])
    assert (bytes(given.format()), given.size().toTuple()) == (b"png", gets)
    assert os.path.dirname(shown[-1]) == wall.CONVERTED and wall.same_file(wall.current(), original)


def test_full_quality_leaves_the_rest_alone(lib):
    folder, shown = lib
    png, jpg = picture(folder / "a.png"), picture(folder / "b.jpg")
    wall.apply(jpg, background=False)
    assert shown[-1] == jpg                               # off: the picture itself
    wall.save_settings(fullQuality=True)
    wall.apply(png, background=False)
    assert shown[-1] == png                               # already a PNG
    assert wall._windows_copy(jpg) == jpg                 # what the lock screen gets


def test_a_copy_on_another_screen_is_kept(lib):
    folder, _ = lib
    wall.save_settings(fullQuality=True)
    on_screen = wall._per_screen_for_tests
    for name, screen in (("a.jpg", 0), ("b.jpg", 1), ("c.jpg", 0)):
        wall.apply(picture(folder / name), background=False, screen=screen)
        for f in os.listdir(wall.CONVERTED):              # as if a while had passed
            os.utime(os.path.join(wall.CONVERTED, f), (1, 1))
    wall.apply(picture(folder / "d.jpg"), background=False, screen=0)
    left = {f.split("-")[0] for f in os.listdir(wall.CONVERTED)}
    assert os.path.exists(on_screen["RIGHT"]) and left == {"b", "c", "d"}      # c was still up when d was made


def test_full_quality_moves_out_of_the_registry_once(lib, monkeypatch):
    was_there = []
    monkeypatch.setattr(platform_win, "drop_jpeg_quality", lambda: was_there.append(1) or True)
    wall.migrate()
    assert was_there == [] and not os.path.exists(wall.SETTINGS)               # a new installation: nothing to move
    with open(wall.SETTINGS, "w") as f:
        f.write('{"galleryStyle": 2}')                                         # an earlier version's settings
    wall.migrate()
    wall.migrate()
    assert was_there == [1] and wall.settings()["fullQuality"] is True and wall.settings()["galleryStyle"] == 2


# ---- pictures and downloads -------------------------------------------------------------------------------------

def test_thumbnails_cover_640_by_360(lib):
    folder, _ = lib
    thumb = wall.make_thumb(picture(folder / "square.jpg", 1000, 1000))
    assert QImageReader(thumb).size().width() == 640 and QImageReader(thumb).size().height() == 360


def test_it_says_how_large_each_picture_is(lib):
    """For the gallery's Stage. Those that cannot be read, or no longer, are left out and do not stop the others."""
    folder, _ = lib
    picture(folder / "a b.jpg", 1600, 900)
    (folder / "broken.jpg").write_bytes(b"not a picture")
    wall.make_thumb(picture(folder / "broken later.jpg"))
    (folder / "broken later.jpg").write_bytes(b"not a picture")
    os.utime(folder / "broken later.jpg", (1, 1))             # its thumbnail is newer, and stays
    picture(folder / "c.png", 700, 500)
    said = []
    assert wall.run(["thumbs", "--sizes"], say=said.append) == 0
    assert said[:-1] == ["1600x900 a b.jpg", "700x500 c.png"]


def _jpeg(width, height, fmt=b"jpg") -> bytes:
    img = QImage(width, height, QImage.Format_RGB32)
    img.fill(QColor("#335577"))
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    img.save(buffer, fmt.decode(), 90)
    return bytes(buffer.data())


@pytest.mark.parametrize("width,height,fmt,same_bytes,expect", [
    (3840, 2160, b"jpg", True, (3840, 2160)),      # fits: kept byte for byte
    (7680, 4320, b"jpg", False, (3840, 2160)),     # 8K: scaled down to what the screen needs
    (3840, 2160, b"png", False, (3840, 2160)),     # not a JPEG: converted
])
def test_downloads_are_sized_for_the_screen(lib, monkeypatch, width, height, fmt, same_bytes, expect):
    data = _jpeg(width, height, fmt)
    monkeypatch.setattr(wall, "get", lambda url, binary=False, **kw: data)
    out = wall.download("wallhaven-abc123", "https://example.invalid/x", (3840, 2160), say=lambda _: None)
    size = QImageReader(out).size()
    assert (size.width(), size.height()) == expect
    assert (open(out, "rb").read() == data) is same_bytes
    assert os.path.exists(wall.thumb_path(out))


def test_pictures_come_from_wallhaven_by_id_and_from_alpha_coders_by_address(lib, monkeypatch):
    asked = []

    def get(url, binary=False, **kw):
        asked.append(url)
        if binary:
            return _jpeg(3840, 2160)
        rating = {"good11": "sfw", "sketch": "sketchy"}.get(url.rpartition("/")[2])
        return {"data": {"id": "good11", "purity": rating, "path": "https://w.wallhaven.cc/full/x.jpg"}} if rating else None
    monkeypatch.setattr(wall, "get", get)
    address = "https://images7.alphacoders.com/131/1311951.png"

    def added(what):
        asked.clear()
        n, last = wall.add([what], say=lambda _: None)
        return n, os.path.basename(last or "")
    assert added("good11") == (1, "wallhaven-good11.jpg")
    assert added(address) == (1, "alphacoders-1311951.jpg") and asked == [address]
    assert added(address) == (0, "alphacoders-1311951.jpg") and asked == []          # in the library already
    assert added("sketch") == (0, "")
    for other in ("https://example.com/131/1.jpg", "https://images.alphacoders.com.example.com/1/2.jpg",
                  "http://images.alphacoders.com/1/2.jpg", "https://images.alphacoders.com/1/2.jpg?x=/../3.jpg"):
        assert added(other) == (0, "") and all(url.startswith(wall.API) for url in asked)


def test_every_search_leaves_the_same_tags_out(lib, monkeypatch):
    """The gallery, this app and the Plasma widget's `wall` each keep the list."""
    ui = Path(__file__).resolve().parents[2] / "widgets-panel" / "wallpapers" / "contents"
    gallery = re.search(r"var unwanted = \[(.*?)\]", (ui / "ui" / "gallery" / "search.js").read_text("utf-8"), re.S)
    plasma = re.search(r'^UNWANTED = """(.*?)"""', (ui / "code" / "wall").read_text("utf-8"), re.S | re.M)
    here = re.split(r",\s+", wall.UNWANTED)
    assert len(here) > 25
    assert re.findall(r'"([^"]+)"', gallery.group(1)) == here == re.split(r",\s+", plasma.group(1))
    assert '-ecchi' in wall.CLEAN and '-"bunny suit"' in wall.CLEAN and "-lying" not in wall.CLEAN


def test_pictures_nobody_chose_are_held_to_more(lib, monkeypatch):
    """The daily one, and what `wall fetch` brings when it is not told what to look for."""
    source = Path(__file__).resolve().parents[2] / "widgets-panel" / "wallpapers" / "contents" / "code" / "wall"
    plasma = re.search(r'^UNCHOSEN = """(.*?)"""', source.read_text("utf-8"), re.S | re.M)
    assert re.split(r",\s+", plasma.group(1)) == re.split(r",\s+", wall.UNCHOSEN)
    assert wall.SPOTLESS.startswith(wall.CLEAN + " -") and "-lying" in wall.SPOTLESS and '-"tight clothing"' in wall.SPOTLESS

    def asked(run):
        urls = []
        monkeypatch.setattr(wall, "get", lambda url, binary=False, **kw: urls.append(url))
        run()
        return [wall.urllib.parse.parse_qs(wall.urllib.parse.urlsplit(url).query) for url in urls]

    def daily():
        with pytest.raises(wall.WallError):
            wall.daily(say=lambda _: None)
    words = asked(lambda: wall.fetch(1, ["ben", "10"], say=lambda _: None))
    none, today = asked(lambda: wall.fetch(1, [], say=lambda _: None)), asked(daily)
    assert words and none and today and all(q["purity"] == ["100"] for q in words + none + today)
    assert all(q["q"] == [f"ben 10 {wall.CLEAN}"] for q in words)
    assert all(q["q"][0].endswith(wall.SPOTLESS) for q in none + today)


@pytest.mark.parametrize("screens, says", [
    ([(1920, 1080)], "3840x2160 (largest screen 1920x1080)"),
    ([(1920, 1080), (1440, 2560)], "3840x2160 (largest screen 1440x2560)"),
    ([(5120, 2880), (3840, 2160)], "5120x2880 (largest screen 5120x2880)"),
    ([], "3840x2160"),
])
def test_downloads_are_sized_for_the_largest_screen_and_at_least_4k(lib, monkeypatch, screens, says):
    monkeypatch.setattr(platform_win, "screen_modes", lambda: screens)
    lines = []
    assert wall.run(["size"], say=lines.append) == 0 and lines == [says]


# ---- accent colours ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("colour", ["#c0392b", "#1abc9c", "#2e86de", "#f1c40f", "#8e44ad", "#808080", "#0b0b2b"])
@pytest.mark.parametrize("dark", [True, False])
def test_the_accent_is_readable_in_windows(tmp_path, colour, dark):
    bg, _text, on_accent = wall.windows_ui(dark)
    pick = wall.accent_family(picture(tmp_path / "p.jpg", 320, 180, colour), wall.windows_ui(dark))["accent"]
    assert wall._contrast(pick, on_accent) >= 4.5, "text on the accent (WCAG AA)"
    assert wall._contrast(pick, bg) >= (6.0 if dark else 3.0), "the accent against the window"


def test_a_grey_photo_gets_summit_teal(tmp_path):
    assert wall.pick_seed(picture(tmp_path / "grey.jpg", 320, 180, "#777777")) is None


def test_windows_shades_step_down_around_the_pick(tmp_path):
    path = picture(tmp_path / "red.jpg", 320, 180, "#c0392b")
    for dark in (True, False):
        shades = wall.windows_shades(path, dark)
        lightness = [wall._lightness(shades[name]) for name in platform_win.SHADES]
        assert lightness == sorted(lightness, reverse=True)
        shown = shades["light2" if dark else "dark1"]
        assert shown == wall.accent_family(path, wall.windows_ui(dark))["accent"]


# ---- settings and the daily photos ----------------------------------------------------------------------------

def test_settings_keep_known_keys(lib):
    assert wall.settings()["galleryStyle"] == 1
    wall.save_settings(galleryStyle=2, nonsense=True)
    assert wall.settings()["galleryStyle"] == 2 and "nonsense" not in wall.settings()


def test_daily_keeps_the_last_30_and_never_the_one_in_use(lib):
    folder, _ = lib
    paths = [picture(folder / f"wallhaven-d{n:02}.jpg", 64, 36) for n in range(33)]
    wall.apply(paths[0], background=False)                    # the oldest is on the desktop
    for p in paths:
        wall._remember_daily(p)
    left = {os.path.basename(p) for p in wall.library()}
    assert len(left) == wall.DAILY_KEEP                       # 30 in all, the one in use among them
    assert os.path.basename(paths[0]) in left                 # in use: kept although the oldest
    assert os.path.basename(paths[1]) not in left             # the oldest one not in use: gone
    assert os.path.basename(paths[-1]) in left


# ---- the shortcut -----------------------------------------------------------------------------------------------

def test_shortcuts_parse():
    from summit_wallpapers.app import parse_hotkey
    assert parse_hotkey("Win+Alt+W") == (platform_win.MOD_WIN | platform_win.MOD_ALT, 0x57)
    assert parse_hotkey("Ctrl+Shift+F5") == (platform_win.MOD_CONTROL | platform_win.MOD_SHIFT, 0x74)
    assert parse_hotkey("Off") == (0, 0)
    assert parse_hotkey("W") == (0, 0)                        # a shortcut needs a modifier


# ---- several screens -------------------------------------------------------------------------------------------

def test_a_picture_for_one_screen_leaves_the_main_one(lib):
    folder, shown = lib
    a, b = picture(folder / "a.jpg"), picture(folder / "b.jpg")
    wall.apply(a, background=False)
    done = wall.apply(b, background=False, screen=1)
    assert not done.main and wall._per_screen_for_tests["RIGHT"] == b
    assert wall.same_file(wall.current(), a)                  # the main screen, the ring and the lock screen stay
    with pytest.raises(wall.WallError, match="no screen 3"):
        wall.apply(a, background=False, screen=2)


def test_each_screen_gets_its_own_picture(lib):
    folder, _ = lib
    for n in "abcd":
        picture(folder / f"{n}.jpg")
    for _ in range(10):
        wall.random_each_screen(background=False)
        screens = wall._per_screen_for_tests
        assert screens["MAIN"] != screens["RIGHT"]


# ---- favourites, hidden pictures, credits ------------------------------------------------------------------------

def test_hidden_pictures_never_come_up_and_favourites_come_up_more(lib, monkeypatch):
    folder, _ = lib
    pics = [picture(folder / f"{n}.jpg") for n in "abcde"]
    wall.set_mark(pics[1], "hidden", True)
    wall.set_mark(pics[2], "favourites", True)
    counts = {p: 0 for p in pics}
    monkeypatch.setattr(wall, "current", lambda: "")
    for _ in range(2000):
        pool, weights = wall._shuffle_pool("")
        counts[wall.random.choices(pool, weights)[0]] += 1
    assert counts[pics[1]] == 0
    others = sum(counts[p] for p in (pics[0], pics[3], pics[4])) / 3
    assert 2.4 < counts[pics[2]] / others < 3.6               # about three times as often
    wall.set_mark(pics[2], "hidden", True)                     # a picture is a favourite or hidden, not both
    assert wall.is_marked(pics[2], "hidden") and not wall.is_marked(pics[2], "favourites")


def test_a_favourite_daily_photo_is_never_deleted(lib):
    folder, _ = lib
    paths = [picture(folder / f"wallhaven-f{n:02}.jpg", 64, 36) for n in range(34)]
    wall.apply(paths[-1], background=False)
    wall.set_mark(paths[0], "favourites", True)
    for p in paths:
        wall._remember_daily(p)
    assert os.path.exists(paths[0]) and not os.path.exists(paths[1])


def test_credits_link_to_the_photos_page():
    assert wall.photo_page("C:\\x\\wallhaven-e7kpl8.jpg") == "https://wallhaven.cc/w/e7kpl8"
    assert wall.photo_page("C:\\x\\alphacoders-1311951.jpg") == "https://wall.alphacoders.com/big.php?i=1311951"
    assert wall.photo_page("C:\\x\\my-photo.jpg") == ""
