"""Discover (gallery/Discover.qml, shared with the Plasma widget) against stand-ins for Wallhaven and Alpha Coders on
this computer: where it looks and in which order, what it never asks for, and what it does when a site says no."""
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import pytest
from PySide6.QtCore import QEvent, QUrl
from PySide6.QtQml import QQmlComponent, QQmlEngine, QQmlExpression
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[2]
GALLERY = ROOT / "widgets-panel" / "wallpapers" / "contents" / "ui" / "gallery"
UHD, QHD, FHD = (3840, 2160), (2560, 1440), (1920, 1080)
KEY = "good-key"


class Sites:
    """Both sites. Pictures are found by tag the way Wallhaven does it: every word in some tag, a "quoted" phrase
    within one, and nothing that carries an excluded one."""

    def __init__(self):
        self.pictures, self.coded, self.asked = [], [], []
        self.refuse = {}            # site -> list of (status, headers, reply) to give before answering again
        self.slow = {}              # a word in the search -> seconds to wait
        self.tagged = True          # Alpha Coders found a tag of that name...
        self.tag = ""               # ...or of this one

    def add(self, count, tags, size=UHD, kind="100", coded=False):
        into = self.coded if coded else self.pictures
        for _ in range(count):
            into.append({"n": len(into) + 1, "tags": tags, "size": size, "kind": kind,
                         "bytes": len(into) + (2000000 if coded else 1000000)})

    def answer(self, site, p):
        self.asked.append((site, p))
        time.sleep(next((s for word, s in self.slow.items() if word in p.get("q", p.get("term", ""))), 0))
        if self.refuse.get(site):
            return self.refuse[site].pop(0)
        page = int(p["page"])
        if site == "alpha":
            if p["auth"] != KEY:
                return 200, {}, {"error": "invalid_auth", "success": False}
            shown = self.coded[(page - 1) * 30:page * 30]
            reply = {"success": True, "contents": [self.coder(c) for c in shown]}
            return 200, {}, {**reply, "tag": {"name": self.tag or p["term"]}} if self.tagged else reply
        found = [w for w in self.pictures if self.matches(w, p)]
        return 200, {}, {"data": [self.haven(w) for w in found[(page - 1) * 24:page * 24]],
                         "meta": {"total": len(found), "last_page": max(1, -(-len(found) // 24))}}

    @staticmethod
    def matches(w, p):
        least = [int(x) for x in p.get("atleast", "0x0").split("x")]
        if w["size"][0] < least[0] or w["size"][1] < least[1] or not {"100": 1, "010": 2}[w["kind"]] & int(
                {"100": 1, "010": 2, "110": 3}[p["categories"]]):
            return False
        for no, phrase, word in re.findall(r'(-?)(?:"([^"]+)"|(\S+))', p["q"]):
            hit = any(re.search(rf"\b{re.escape(phrase or word)}\b", t) for t in w["tags"])
            if hit == bool(no):
                return False
        return True

    @staticmethod
    def haven(w):
        return {"id": f"w{w['n']}", "path": "https://example.invalid/full.jpg", "thumbs": {"large": ""},
                "dimension_x": w["size"][0], "dimension_y": w["size"][1], "file_size": w["bytes"], "colors": ["#112233"]}

    @staticmethod
    def coder(c):
        address = "https://images%d.alphacoders.com/1/" % (c["n"] % 9)
        return {"src": f"{address}{c['n']}.jpg", "thumb": "", "thumb_350": "", "thumb_800": f"{address}thumb-800-{c['n']}.jpg",
                "thumb_1920": f"{address}thumb-1920-{c['n']}.jpg", "width": c["size"][0], "height": c["size"][1],
                "file_size": c["bytes"], "name": c["tags"][0], "alt_text": "", "tags": [{"name": t} for t in c["tags"]]}

    def searches(self, site="wallhaven"):
        """What it was asked for, without the counting that comes before a typed search."""
        return [p for s, p in self.asked if s == site and (site == "alpha" or "atleast" in p)]


@pytest.fixture(scope="module")
def engine():
    app = QApplication.instance() or QApplication([])
    yield QQmlEngine()
    app.processEvents()


@pytest.fixture
def desk(engine):
    """(sites, discover, js): JS(code) runs in a small stand-in for the gallery's main.qml."""
    sites = Sites()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            status, headers, reply = sites.answer(url.path.strip("/"), dict(parse_qsl(url.query)))
            body = reply if isinstance(reply, bytes) else json.dumps(reply).encode()
            try:
                self.send_response(status)
                for name, value in {**headers, "Content-Length": len(body)}.items():
                    self.send_header(name, str(value))
                self.end_headers()
                self.wfile.write(body)
            except OSError:
                pass                                     # the search was given up meanwhile

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    here = f"http://127.0.0.1:{server.server_port}"
    component = QQmlComponent(engine)
    component.setData(f"""
        import QtQuick
        import "{GALLERY.as_uri()}"
        import "{GALLERY.as_uri()}/search.js" as Search
        Item {{
            id: root
            property int tab: 1
            property bool open: false
            property size wanted: Qt.size(3840, 2160)
            property size screenSize: Qt.size(3840, 2160)
            property string alphaKey: ""
            property int settingsOpened: 0
            function openSettings() {{ settingsOpened++ }}
            property alias discover: d
            Discover {{ id: d; app: root; wallhaven: "{here}/wallhaven"; alphaCoders: "{here}/alpha" }}
            function plain(typed) {{ return Search.plain(typed) }}
            function plainer(typed) {{ return Search.plainer(typed) }}
            function unsafe(text) {{ return Search.isUnsafe(text) }}
            function files() {{ return Array.from({{ length: d.results.count }}, (_, i) => d.results.get(i).file) }}
            // as the gallery does at the end of the list, until nothing more comes
            property bool scrolling: false
            Timer {{ interval: 5; repeat: true; running: root.scrolling && !d.ended; onTriggered: d.more() }}
        }}""".encode(), QUrl.fromLocalFile(str(GALLERY.parent / "test.qml")))
    root = component.create()
    assert root is not None, component.errorString()

    def js(code):
        run = QQmlExpression(engine.contextForObject(root), root, code)
        value = run.evaluate()[0]
        assert not run.hasError(), run.error().toString()
        return value.toVariant() if hasattr(value, "toVariant") else value

    yield sites, root, js
    root.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    server.shutdown()
    server.server_close()


def until(js, condition, seconds=8):
    end = time.monotonic() + seconds
    while not js(condition):
        assert time.monotonic() < end, f"still not {condition}: {js('discover.summary')}, {js('discover.trouble')!r}"
        QApplication.processEvents()
        time.sleep(0.002)


def look(js, words, typed=True):
    """Search and scroll to the very end; returns the pictures shown."""
    js(f"discover.load({json.dumps(words)}, {json.dumps(typed)}), scrolling = true, open = true")
    until(js, "discover.ended")
    return js("files()")


# ---- Wallhaven ----------------------------------------------------------------------------------------------------

def test_nothing_is_asked_before_it_is_opened(desk):
    """The gallery asks for more as it is built, even when it opens on the library."""
    sites, root, js = desk
    js("discover.more()")
    assert not js("discover.loading") and js("discover.steps === null")
    js("open = true")
    until(js, "!discover.loading")
    assert sites.asked and all(p["q"] for _, p in sites.asked)


def test_it_starts_with_a_topic_and_loads_every_page(desk):
    sites, _, js = desk
    sites.add(60, ["mountains"])
    js("scrolling = true, open = true")
    until(js, "discover.ended")
    assert js("files()") == [f"wallhaven-w{n}" for n in range(1, 61)]
    assert [p["page"] for p in sites.searches() if p["atleast"] == "3840x2160"] == ["1", "2", "3"]
    assert js("discover.summary") == "60 pictures, 4K and up"


def test_the_largest_come_first_and_none_is_much_smaller_than_the_screen(desk):
    sites, _, js = desk
    for size in (FHD, QHD, UHD):
        sites.add(3, ["mountains"], size)
    sites.add(2, ["forest"])
    fhd, qhd, uhd = ([f"wallhaven-w{n}" for n in range(first, first + 3)] for first in (1, 4, 7))
    assert look(js, "mountains", typed=False) == uhd + qhd                      # a 4K screen
    assert js("discover.summary") == "6 pictures, 1440p and up"
    js("screenSize = Qt.size(1080, 1920)")                                      # an upright one
    until(js, "discover.ended && files().length === 9")
    assert js("files()") == uhd + fhd + qhd                                     # those two are one step, in Wallhaven's order
    look(js, "forest", typed=False)
    assert js("discover.summary") == "2 pictures, 4K and up"                    # nothing smaller among them


def test_a_topics_word_that_was_typed_is_no_topic(desk):
    """The gallery marks the topic it shows and moves its row there. A search for the same word is not that topic."""
    _, _, js = desk
    for words, typed, marked in [("snow", False, "snow"), ("snow", True, ""), ("ben 10", True, ""), ("snow", False, "snow")]:
        js(f"discover.load({json.dumps(words)}, {json.dumps(typed)})")
        assert js("discover.chosen") == marked


@pytest.mark.parametrize("screen, sizes", [
    ((1366, 768), ["3840x2160", "1920x1080"]), ((1920, 1200), ["3840x2160", "1920x1200"]),
    ((2560, 1440), ["3840x2160", "2560x1440"]), ((2560, 1600), ["3840x2160", "2560x1440"]),
    ((1440, 3440), ["3840x2160", "2560x1440"]), ((3840, 2160), ["3840x2160", "2560x1440"]),
    ((5120, 2880), ["5120x2880", "3413x1920"]),
])
def test_the_sizes_asked_for(desk, screen, sizes):
    sites, _, js = desk
    js("screenSize = Qt.size(%d, %d)" % screen)
    if screen[0] > 3840:
        js("wanted = screenSize")                                               # what `wall size` says then
    look(js, "mountains", typed=False)
    assert [p["atleast"] for p in sites.searches()] == sizes


def test_a_name_is_one_phrase_and_a_description_is_not(desk):
    sites, _, js = desk
    sites.add(4, ["ben 10", "cartoon"])
    sites.add(1, ["ben foster", "10 bullets"])
    sites.add(5, ["mountains", "fog", "foggy"])
    assert look(js, "ben 10") == [f"wallhaven-w{n}" for n in range(1, 5)]
    assert len(look(js, "foggy mountains")) == 5


def test_anime_only_where_it_belongs(desk):
    sites, _, js = desk
    sites.add(1, ["naruto"])
    sites.add(9, ["naruto"], kind="010")
    sites.add(30, ["cat"], kind="010")
    sites.add(80, ["cat"])
    assert len(look(js, "naruto")) == 10
    cats = look(js, "cat")
    assert cats == [f"wallhaven-w{n}" for n in [*range(41, 121), *range(11, 41)]]         # real ones first, then the drawn
    assert js("discover.summary") == "110 pictures, 4K and up"                  # none is smaller, though they could be


def test_the_words_nobody_tags_do_not_count(desk):
    sites, _, js = desk
    sites.add(4, ["ben 10"])
    for typed in ("ben 10 wallpaper 4k", "Ben 10 HD Wallpapers", "ben10", "ben 10 pictures for my pc", '"ben 10'):
        assert len(look(js, typed.lower())) == 4, typed


def test_what_is_typed_is_tidied(desk):
    _, _, js = desk
    for typed, searched in {
        "Naruto HD Wallpapers 1080p": "Naruto", "full hd space 3840x2160": "space", "wall paper cars": "cars",
        "wallpaper 4k": "wallpaper 4k",                     # nothing else left
        'id:123 "open': "id 123 open", "spider-man": "spider-man", "mountains -snow -": "mountains -snow",
        "NBA 2K25": "NBA 2K25",
    }.items():
        assert js(f"plain({json.dumps(typed)})") == searched
    for typed, looser in {"ben10": "ben 10", "naruto pictures for my pc": "naruto", "naruto": "", "the": ""}.items():
        assert js(f"plainer({json.dumps(typed)})") == looser


def test_only_words_that_have_to_be_are_blocked(desk):
    _, _, js = desk
    for text in ("sexy girl", "Bikinis", "bikini, bottom left", "nudes", "NSFW", "see-through dress", "a swimsuit", "ass"):
        assert js(f"unsafe({json.dumps(text)})"), text
    for text in ("assassins creed", "brave", "glass", "flying", "sussex", "women", "spider-man bodysuit", "lolita fashion",
                 "SpongeBob in Bikini Bottom", "Kick-Ass", "kick ass 2", "a kitten lying on a blanket", "furry", "barefoot", "thigh-high boots"):
        assert not js(f"unsafe({json.dumps(text)})"), text


def test_a_looser_search_only_when_there_is_nothing(desk):
    sites, _, js = desk
    sites.add(1, ["tom and jerry"], kind="010")
    sites.add(5, ["tom hanks", "jerry maguire"])
    assert look(js, "tom and jerry") == ["wallhaven-w1"]
    assert js("discover.summary") == "1 picture, 4K and up"


def test_every_request_is_for_safe_pictures(desk):
    sites, _, js = desk
    sites.add(3, ["beach"])
    sites.add(3, ["beach", "bikini"])
    assert len(look(js, "beach")) == 3 and len(look(js, "beach", typed=False)) == 3
    source = (GALLERY / "search.js").read_text(encoding="utf-8")
    words = re.findall(r'"([^"]+)"', re.search(r"var unwanted = \[(.*?)\]", source, re.S).group(1))
    assert len(words) > 25
    for site, p in sites.asked:
        assert p["purity"] == "100"
        assert all(f" -{w}" in p["q"] or f' -"{w}"' in p["q"] for w in words)


def test_alpha_coders_is_trusted_until_a_word_gives_it_away(desk):
    sites, _, js = desk
    today = ["swimsuit", "Bikini", "lingerie", "Cleavage", "sexy", "ecchi", "Naked Snake", "Gore Magala", "Sex Pistols",
             'The "Hentai" Prince and the Stony Cat', "Hentai Ouji to Warawanai Neko.", "Lolita fashion", "Pornstar",
             "a kitten lying down"]
    bad = ["Hentai", "Hentai Princess", "porn", "NSFW", "Nude", "nude_girls", "Nudity", "Topless", "Erotic art",
           "upskirt", "loli", "bondage"]
    for tag in today + bad:
        sites.add(1, ["beach", tag], coded=True)
    sites.add(1, ["beach", "swimsuit"])                          # on Wallhaven people rate their own pictures
    js(f"alphaKey = {json.dumps(KEY)}")
    assert look(js, "beach") == [f"alphacoders-{n}" for n in range(1, len(today) + 1)]


def test_a_film_with_such_a_word_in_its_name_is_found(desk):
    sites, _, js = desk
    sites.add(2, ["kick-ass", "movies"])
    sites.add(1, ["kick-ass", "bikini"])
    sites.add(1, ["kick-ass"], coded=True)
    js(f"alphaKey = {json.dumps(KEY)}")
    for typed in ("Kick-Ass wallpaper", "kick ass"):
        assert look(js, typed.lower()) == ["wallhaven-w1", "wallhaven-w2", "alphacoders-1"], typed


def test_tall_pictures_are_neither_asked_for_nor_shown(desk):
    sites, _, js = desk
    sites.add(1, ["ben 10"])
    sites.add(1, ["ben 10"], (3840, 5760), coded=True)
    sites.add(1, ["ben 10"], coded=True)
    js(f"alphaKey = {json.dumps(KEY)}")
    assert look(js, "ben 10") == ["wallhaven-w1", "alphacoders-2"]
    assert {p["ratios"] for p in sites.searches()} == {"landscape"}
    assert {p["min_ratio"] for p in sites.searches("alpha")} == {"1.25"}


def test_an_unsafe_search_is_never_sent(desk):
    sites, _, js = desk
    js(f"alphaKey = {json.dumps(KEY)}")
    for typed in ("sexy girl", "nude", "id:1 porn", "Bikinis"):
        assert look(js, typed) == []
        assert "safe for work" in js("discover.ending") and js("discover.remedy") == ""
    assert sites.asked == []


def test_an_answer_to_an_earlier_search_is_ignored(desk):
    sites, _, js = desk
    sites.add(3, ["slow"])
    sites.add(2, ["quick"])
    sites.slow["slow"] = 0.4
    js("discover.load('slow', false), open = true")
    assert look(js, "quick", typed=False) == ["wallhaven-w4", "wallhaven-w5"]
    end = time.monotonic() + 0.8
    while time.monotonic() < end:
        QApplication.processEvents()
    assert js("files()") == ["wallhaven-w4", "wallhaven-w5"]


def test_told_to_slow_down_it_waits_and_goes_on(desk):
    sites, _, js = desk
    sites.add(30, ["space"])
    sites.refuse["wallhaven"] = [(429, {"Retry-After": "2"}, {"error": "Too Many Requests"})]
    js("discover.load('space', false), scrolling = true, open = true")
    until(js, "discover.summary === 'One moment…'")
    until(js, "discover.ended")
    assert js("discover.results.count") == 30


def test_without_a_connection_it_says_so_and_tries_again(desk):
    sites, _, js = desk
    sites.add(30, ["space"])
    sites.refuse["wallhaven"] = [(503, {}, b"<html>")]
    assert look(js, "space", typed=False) == []
    assert (js("discover.ending"), js("discover.remedy")) == ("Could not reach Wallhaven.", "Try again")
    js("discover.remedied()")
    until(js, "discover.ended && !discover.failed")
    assert js("discover.results.count") == 30


def test_a_smaller_step_with_nothing_new_is_not_read_through(desk):
    sites, _, js = desk
    sites.add(100, ["space"])
    js("screenSize = Qt.size(2560, 1440)")
    assert len(look(js, "space", typed=False)) == 100
    assert [(p["atleast"], p["page"]) for p in sites.searches()] == [("3840x2160", str(n)) for n in range(1, 6)] + [("2560x1440", "1")]


def test_only_plain_ids_are_accepted(desk):
    sites, _, js = desk
    sites.add(2, ["space"])
    sites.pictures[0]["n"] = "1\ntouch /tmp/x"
    assert look(js, "space", typed=False) == ["wallhaven-w2"]


def test_opening_it_again_asks_again_only_after_a_failure(desk):
    sites, _, js = desk
    assert look(js, "space", typed=False) == []             # nothing there: an answer too
    asked = len(sites.asked)
    js("open = false"), js("open = true")
    assert js("discover.ended") and len(sites.asked) == asked
    sites.add(2, ["space"])
    sites.refuse["wallhaven"] = [(503, {}, b"<html>")]
    look(js, "space", typed=False)
    js("open = false"), js("open = true")
    until(js, "discover.ended && discover.results.count === 2")


def test_back_online_nothing_found_is_not_no_connection(desk):
    sites, _, js = desk
    sites.refuse["wallhaven"] = [(503, {}, b"<html>")] * 2                      # both counts before a typed search
    assert look(js, "qzxqzx") == [] and js("discover.failed")
    while sites.refuse["wallhaven"]:
        QApplication.processEvents()
    asked = len(sites.asked)
    js("discover.more()")                                   # scrolling on does not ask again, the button does
    assert not js("discover.loading") and js("discover.remedy") == "Try again"
    js("discover.remedied()")
    until(js, "discover.ended")
    assert len(sites.asked) > asked
    assert not js("discover.failed") and js("discover.summary") == "No pictures"


def test_a_list_from_a_while_ago_is_asked_for_again(desk):
    sites, _, js = desk
    sites.add(2, ["space"])
    look(js, "space", typed=False)
    sites.add(1, ["space"])                                 # somebody posts a new one
    js("open = false"), js("open = true")
    assert js("discover.results.count") == 2                # just closed and opened: the same list, at once
    js("open = false"), js("discover.loadedAt -= 2 * 3600 * 1000"), js("open = true")
    until(js, "discover.results.count === 3")


# ---- Alpha Coders -------------------------------------------------------------------------------------------------

def test_without_a_key_it_is_never_asked(desk):
    sites, _, js = desk
    sites.add(2, ["ben 10"])
    look(js, "ben 10")
    assert sites.searches("alpha") == []
    assert "Alpha Coders" in js("discover.ending") and js("discover.remedy") == "Add a key"
    js("discover.remedied()")
    assert js("settingsOpened") == 1


def test_with_a_key_it_goes_on_where_wallhaven_ends(desk):
    sites, _, js = desk
    sites.add(2, ["ben 10"])
    sites.add(3, ["ben 10"], QHD, coded=True)
    sites.add(37, ["ben 10"], coded=True)
    sites.add(1, ["ben 10", "hentai"], coded=True)
    sites.add(1, ["ben 10"], FHD, coded=True)
    js(f"alphaKey = {json.dumps(KEY)}")
    assert look(js, "ben 10 wallpaper") == ["wallhaven-w1", "wallhaven-w2"] + [
        f"alphacoders-{n}" for n in [*range(4, 31), 1, 2, 3, *range(31, 41)]]          # the largest of a page first
    asked = sites.searches("alpha")
    assert [p["page"] for p in asked] == ["1", "2"]
    assert (asked[0]["term"], asked[0]["content_type"], asked[0]["width"], asked[0]["height"], asked[0]["operator"]) == (
        "ben 10", "wallpaper", "2560", "1440", "min")
    last = js("(() => { const p = discover.results.get(41); return [p.ask, p.from, p.wide, p.high] })()")
    assert last == ["https://images4.alphacoders.com/1/40.jpg", "Alpha Coders", 3840, 2160]
    assert js("discover.summary") == "42 pictures, 1440p and up"
    assert (js("discover.ending"), js("discover.remedy")) == ("That is all of them.", "")


@pytest.mark.parametrize("tagged", [True, False])
def test_its_word_is_not_taken_for_what_a_picture_shows(desk, tagged):
    sites, _, js = desk
    sites.tagged = tagged
    sites.add(2, ["ben 10 alien force"], coded=True)
    sites.add(2, ["big ben at night"], coded=True)
    js(f"alphaKey = {json.dumps(KEY)}")
    assert look(js, "ben 10") == ["alphacoders-1", "alphacoders-2"]


@pytest.mark.parametrize("tagged", [True, False])
@pytest.mark.parametrize("typed", [True, False])
def test_what_a_search_leaves_out_is_left_out_there_too(desk, tagged, typed):
    sites, _, js = desk
    sites.tagged = tagged
    sites.add(1, ["cartoon", "Anime"], coded=True)
    sites.add(1, ["cartoon", "movie"], coded=True)
    js(f"alphaKey = {json.dumps(KEY)}")
    assert look(js, "cartoon -anime", typed=typed) == ["alphacoders-2"]
    assert sites.searches("alpha")[0]["term"] == "cartoon"


def test_a_tag_by_another_name_counts(desk):
    sites, _, js = desk
    sites.tag = "Spider-Man"                                # what it makes of "spiderman"
    sites.add(1, ["marvel", "Spider-Man"], coded=True)
    sites.add(1, ["marvel", "Hulk"], coded=True)
    js(f"alphaKey = {json.dumps(KEY)}")
    assert look(js, "spiderman") == ["alphacoders-1"]


def test_the_same_file_is_not_shown_twice(desk):
    sites, _, js = desk
    sites.add(2, ["samurai jack"])
    sites.add(5, ["samurai jack"], coded=True)
    sites.coded[1]["bytes"] = sites.pictures[1]["bytes"] = sites.pictures[0]["bytes"]
    sites.coded[3]["bytes"] = sites.coded[4]["bytes"] = 0                       # not told
    js(f"alphaKey = {json.dumps(KEY)}")
    assert look(js, "samurai jack") == ["wallhaven-w1", "wallhaven-w2"] + [f"alphacoders-{n}" for n in (1, 3, 4, 5)]


def test_a_topic_asks_it_for_the_topic_alone(desk):
    sites, _, js = desk
    js(f"alphaKey = {json.dumps(KEY)}")
    look(js, 'anime -"anime girls" -women', typed=False)
    assert sites.searches("alpha")[0]["term"] == "anime"


def test_pages_with_nothing_to_show_do_not_use_the_key_up(desk):
    sites, _, js = desk
    sites.add(300, ["ben 10", "hentai"], coded=True)
    js(f"alphaKey = {json.dumps(KEY)}")
    assert look(js, "ben 10") == []
    assert len(sites.searches("alpha")) == 3


@pytest.mark.parametrize("reply, trouble, remedy", [
    ((200, {}, {"error": "invalid_auth", "success": False}), "key", "Open Settings"),
    ((429, {"Retry-After": "40000"}, {"error": "rate_limit", "window": "day", "success": False}), "limit", ""),
    ((502, {}, b"<html>"), "offline", "Try again"),
])
def test_when_it_says_no_wallhavens_pictures_stay(desk, reply, trouble, remedy):
    sites, _, js = desk
    sites.add(2, ["ben 10"])
    sites.add(3, ["ben 10"], coded=True)
    sites.refuse["alpha"] = [reply]
    js(f"alphaKey = {json.dumps(KEY)}")
    assert look(js, "ben 10") == ["wallhaven-w1", "wallhaven-w2"]
    assert (js("discover.trouble"), js("discover.remedy")) == (trouble, remedy)
    assert js("discover.summary") == "2 pictures, 4K and up"
    if remedy == "Try again":
        js("discover.remedied()")
        until(js, "discover.ended && discover.results.count === 5")


def test_it_may_ask_for_a_minutes_pause(desk):
    sites, _, js = desk
    sites.add(35, ["ben 10"], coded=True)
    sites.refuse["alpha"] = [(429, {"Retry-After": "2"}, {"error": "rate_limit", "window": "minute", "success": False})]
    js(f"alphaKey = {json.dumps(KEY)}")
    assert len(look(js, "ben 10")) == 35


def test_a_new_key_is_used_at_once(desk):
    sites, _, js = desk
    sites.add(3, ["ben 10"], coded=True)
    assert look(js, "ben 10") == []
    js(f"alphaKey = {json.dumps(KEY)}")
    until(js, "discover.ended && discover.results.count === 3")
