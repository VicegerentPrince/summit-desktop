"""The taskbar. The gallery opens beside the tray icon, or above Summit's own button, 12 px from the taskbar and never
where that is or comes up. Scrolling counts on the icon and the button themselves, not where another window covers them.
And the button: how it is offered, what a click on it does, and its menu."""
import ctypes
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint, QRect

from summit_wallpapers import app, backend, platform_win, taskbar, wall
from summit_wallpapers.backend import gallery_place

SCREEN = QRect(0, 0, 1536, 864)              # 1920 x 1080 at 125 %
BAR = 48


def slab(place: dict) -> QRect:
    return QRect(place["x"] + place["slabX"], place["y"] + place["slabY"], place["slabW"], place["slabH"])


def bar(screen: QRect, edge: str) -> QRect:
    x, y, w, h = screen.getRect()
    return {"bottom": QRect(x, y + h - BAR, w, BAR), "top": QRect(x, y, w, BAR),
            "left": QRect(x, y, BAR, h), "right": QRect(x + w - BAR, y, BAR, h)}[edge]


def left_over(screen: QRect, edge: str) -> QRect:
    return {"bottom": screen.adjusted(0, 0, 0, -BAR), "top": screen.adjusted(0, BAR, 0, 0),
            "left": screen.adjusted(BAR, 0, 0, 0), "right": screen.adjusted(0, 0, -BAR, 0)}[edge]


@pytest.mark.parametrize("edge", ["bottom", "top", "left", "right"])
@pytest.mark.parametrize("screen", [SCREEN, QRect(-1920, 200, 1920, 1080)])
def test_a_taskbar_that_hides_is_treated_as_if_it_stayed(screen, edge):
    icon = bar(screen, edge).center()
    stays = gallery_place(screen, left_over(screen, edge), icon, edge)
    hides = gallery_place(screen, screen, icon, edge, BAR)
    assert hides == stays
    window = QRect(hides["x"], hides["y"], hides["width"], hides["height"])
    assert not window.intersects(bar(screen, edge)) and screen.contains(slab(hides))


def test_it_opens_12_px_above_the_taskbar_over_the_icon():
    place = gallery_place(SCREEN, SCREEN, QPoint(1300, 840), "bottom", BAR)
    s = slab(place)
    assert (s.width(), s.height()) == (964, 664) and s.y() + s.height() == 864 - BAR - 12
    assert s.x() + s.width() == 1536 - 12                                   # as close to the icon as the screen allows


@pytest.mark.parametrize("icon", [None, QPoint(1300, 930)])
def test_the_icon_may_be_out_of_sight(icon):
    """In the hidden-icons menu, or taken off the screen by a taskbar that hides itself (the shortcut opens the gallery)."""
    place = gallery_place(SCREEN, SCREEN, icon, "bottom", BAR)
    assert SCREEN.contains(slab(place)) and slab(place).bottom() < 864 - BAR


def test_a_sliver_windows_keeps_for_a_hidden_taskbar_changes_nothing():
    assert gallery_place(SCREEN, SCREEN.adjusted(0, 0, 0, -2), QPoint(1300, 840), "bottom", BAR) == \
        gallery_place(SCREEN, SCREEN, QPoint(1300, 840), "bottom", BAR)


def test_a_small_screen_still_fits_it():
    small = QRect(0, 0, 1024, 600)
    assert small.adjusted(12, 12, -12, -BAR - 12).contains(slab(gallery_place(small, small, QPoint(900, 580), "bottom", BAR)))


def test_windows_says_where_its_taskbar_is():
    edge, thickness, hides = platform_win.taskbar()
    assert edge in range(4) and 0 <= thickness < 400 and isinstance(hides, bool)


ICON = QRect(1284, 816, 32, 48)               # the tray icon, in Qt's coordinates
BUTTON = (700, 1020, 755, 1080)              # Summit's own button, in real pixels
MIDDLE, BAR_WINDOW, OTHER_BAR, FLYOUT = (727, 1050), 11, 22, 33


class Clock:
    now = 1000.0


class Summit:
    """The app's own rules for the icon and the button, with Windows and the gallery played by the test."""
    for _name in ("_watch_hover", "_on_icon", "_on_button", "_on_button_found", "_closed_it", "do", "clicked_button",
                  "_say_where", "_on_pin_answered", "second_click", "_on_tray"):
        locals()[_name] = getattr(app.App, _name)

    def __init__(self):
        self.tray = SimpleNamespace(geometry=lambda: self.asked.append("icon") or ICON)
        self.messages = SimpleNamespace(watch_mouse=lambda on: self.watching.append(on))
        self.backend = SimpleNamespace(last_focus_loss=0.0, focus_lost_at=(0, 0), run=lambda *a: self.did.append(a),
                                       openSettings=lambda: self.did.append("settings"))
        self.asked, self.watching, self.did, self.opened = [], [], [], []
        self._finding = SimpleNamespace(submit=lambda ask: self.asked.append("button") or self.pending.append(ask))
        self._button_found = SimpleNamespace(emit=lambda bar, place: self._on_button_found(bar, place))
        self.pending, self.there = [], {BAR_WINDOW: BUTTON}
        self._rect, self._rect_until, self._behind = None, 0.0, False
        self._wheel, self._clicked, self._opened = 60, None, 0.0
        self._gallery_open, self.focus, self._to_say, self.closed, self.focused = False, True, False, 0, 0
        self._button_bar = self._button = self._last_bar = None
        self._button_until, self._last_bar_at, self._looking = 0.0, 0.0, False

    def _find_button(self, bar):
        return self.there.get(bar)

    def _button_now(self, bar):
        return self._find_button(bar)

    def show_gallery(self, open_):
        if open_:
            self.opened.append(self.clicked_button())
            self._opened = self._opened if self._gallery_open else Clock.now
        else:
            self.closed += 1
        self._gallery_open = open_

    def gallery_has_focus(self):
        return self.focus

    def take_focus(self):
        self.focused += 1

    def click_takes_the_focus_at(self, at):
        self.backend.last_focus_loss, self.backend.focus_lost_at, self._gallery_open = Clock.now, at, False


@pytest.fixture
def summit(monkeypatch):
    """summit.point(bar, at) puts the pointer somewhere; Clock.now is the time."""
    Clock.now = 1000.0
    monkeypatch.setattr(app, "time", SimpleNamespace(monotonic=lambda: Clock.now))
    monkeypatch.setattr(platform_win, "main_taskbar", lambda: BAR_WINDOW)
    monkeypatch.setattr(platform_win, "tray_icon_hidden", lambda tip: False)
    monkeypatch.setattr(platform_win, "double_click_time", lambda: 0.5)
    monkeypatch.setattr(app, "QTimer", SimpleNamespace(singleShot=lambda ms, what: it.later.append((ms, what))))
    it = Summit()
    it.later = []

    def point(bar, real=(0, 0), qt=QPoint(0, 0)):
        monkeypatch.setattr(platform_win, "taskbar_under_pointer", lambda: bar)
        monkeypatch.setattr(platform_win, "pointer", lambda: real)
        monkeypatch.setattr(app, "QCursor", SimpleNamespace(pos=lambda: qt))
    it.point = point
    return it


@pytest.mark.parametrize("bar, at, counts", [
    (BAR_WINDOW, ICON.center(), True), (BAR_WINDOW, QPoint(900, 840), False), (None, ICON.center(), False)])
def test_scrolling_counts_on_the_icon_itself(summit, bar, at, counts):
    summit.point(bar, qt=at)
    summit._watch_hover()
    assert summit.watching == [counts] and summit._wheel == (60 if counts else 0)
    assert ("icon" in summit.asked) is (bar is not None)          # Windows is left alone while the pointer is elsewhere


def test_the_arrow_the_icon_hides_behind_is_not_the_icon(summit, monkeypatch):
    """Windows gives the ^ as the place of an icon behind it. In the flyout that opens there, the icon counts."""
    monkeypatch.setattr(platform_win, "tray_icon_hidden", lambda tip: True)
    summit.point(BAR_WINDOW, qt=ICON.center())
    summit._watch_hover()
    summit.point(None)                                            # the pointer goes up into the flyout
    summit._watch_hover()
    summit.point(FLYOUT, qt=ICON.center())
    summit._watch_hover()
    assert summit.watching == [False, False, True]


def test_scrolling_counts_on_the_button_too(summit):
    summit.point(BAR_WINDOW, MIDDLE)
    summit._watch_hover()                                         # the question goes to the other thread
    assert summit.watching == [False] and len(summit.pending) == 1
    summit._watch_hover()                                         # and is asked once, however long that takes
    assert len(summit.pending) == 1
    summit.pending.pop()()
    summit._watch_hover()
    assert summit.watching[-1] is True
    summit.point(BAR_WINDOW, (BUTTON[2], 1050))                   # the button beside it
    summit._watch_hover()
    assert summit.watching[-1] is False
    summit.point(OTHER_BAR, MIDDLE)                               # the same spot, on another screen's taskbar
    summit._watch_hover()
    assert summit.watching[-1] is False and len(summit.pending) == 1


def test_a_click_on_the_button_opens_the_gallery_above_it(summit):
    summit.point(BAR_WINDOW, MIDDLE)
    summit.do("gallery")
    assert summit.opened == [MIDDLE]


def test_the_pointer_may_be_on_its_way_already(summit):
    summit.point(BAR_WINDOW, MIDDLE)
    summit._watch_hover()
    Clock.now += 0.4                                              # a second start takes a moment to get here
    summit.point(None)
    summit.do("gallery")
    summit._gallery_open = False
    Clock.now += 60                                               # started from Start, much later
    summit.do("gallery")
    summit.do("gallery")                                          # and again: it is open, so it comes to the front
    assert summit.opened == [MIDDLE, None] and summit.focused == 1


def test_a_click_on_the_button_closes_an_open_gallery(summit):
    summit.point(BAR_WINDOW, MIDDLE)
    summit.click_takes_the_focus_at((710, 1030))                  # which closes it
    summit.do("gallery", Clock.now + 0.1)
    assert summit.opened == []
    Clock.now += 1.5                                              # the next click opens it again
    summit.do("gallery", Clock.now)
    assert summit.opened == [MIDDLE]


@pytest.mark.parametrize("slow", [0.06, 1.0, 2.5])                # how long a second start needs to say so
@pytest.mark.parametrize("apart", [0.1, 0.45])
@pytest.mark.parametrize("focus_goes", ["before", "after", "not at all"])
def test_a_double_click_opens_the_gallery_and_leaves_it_open(summit, slow, apart, focus_goes):
    """The second half starts one more copy, and Windows takes the focus from the gallery that has just opened."""
    summit.point(BAR_WINDOW, MIDDLE)
    first, second = Clock.now, Clock.now + apart
    Clock.now = first + slow
    summit.do("gallery", first)
    Clock.now = max(Clock.now, second + slow - 0.02)
    if focus_goes == "before":
        assert summit.second_click() is True
    summit.do("gallery", second)
    if focus_goes == "after":
        assert summit.second_click() is True
    assert summit.opened == [MIDDLE] and summit._gallery_open and summit.closed == 0


@pytest.mark.parametrize("slow", [0.06, 1.0, 2.5])
@pytest.mark.parametrize("apart", [0.1, 0.45])
def test_a_double_click_on_an_open_gallery_closes_it(summit, slow, apart):
    summit.point(BAR_WINDOW, MIDDLE)
    summit.click_takes_the_focus_at(MIDDLE)
    first = Clock.now + 0.1
    for clicked in (first, first + apart):
        Clock.now = clicked + slow
        summit.do("gallery", clicked)
    assert summit.opened == []


def test_a_quick_change_of_mind(summit):
    """One click opens it, and one a second later closes it, although it lost the focus "soon after it opened"."""
    summit.point(BAR_WINDOW, MIDDLE)
    summit.do("gallery", Clock.now)
    Clock.now += 1
    assert summit.second_click() is True
    summit.do("gallery", Clock.now)
    assert not summit._gallery_open and summit.closed == 1


@pytest.mark.parametrize("comes_back", [True, False])
def test_the_gallery_is_never_left_open_without_the_focus(summit, comes_back):
    """No click elsewhere would close it then."""
    summit.point(BAR_WINDOW, MIDDLE)
    summit.do("gallery")
    summit.second_click()
    summit.focus = comes_back
    for _ms, what in summit.later:
        what()
    assert summit.focused == 1 and summit._gallery_open is comes_back


def test_the_tray_icon_takes_a_double_click_too(summit):
    summit.point(BAR_WINDOW, qt=ICON.center())
    summit._on_tray(app.QSystemTrayIcon.Trigger)
    Clock.now += 0.2
    assert summit.second_click() is True
    summit._on_tray(app.QSystemTrayIcon.DoubleClick)
    Clock.now += 0.2
    summit._on_tray(app.QSystemTrayIcon.Trigger)                  # and three quick clicks
    assert summit._gallery_open and summit.closed == 0
    Clock.now += 5
    summit._on_tray(app.QSystemTrayIcon.Trigger)
    assert not summit._gallery_open


@pytest.mark.parametrize("bar, at, later", [(None, MIDDLE, 0.2), (BAR_WINDOW, (100, 1050), 0.2), (BAR_WINDOW, MIDDLE, 2)])
def test_losing_the_focus_otherwise_closes_it(summit, bar, at, later):
    """A click elsewhere, on another button, or on this one but not at once."""
    summit.point(BAR_WINDOW, MIDDLE)
    summit.do("gallery")
    Clock.now += later
    summit.point(bar, at)
    assert summit.second_click() is False


def test_an_open_gallery_that_got_no_focus_closes_too(summit):
    """Then the click on the button cannot take it away, and nothing else would close the gallery."""
    summit.point(BAR_WINDOW, MIDDLE)
    summit.focus = False
    summit.do("gallery")
    Clock.now += 5
    summit.do("gallery")
    assert not summit._gallery_open and summit.closed == 1


def test_a_click_elsewhere_and_then_on_the_button(summit):
    summit.click_takes_the_focus_at((300, 300))
    Clock.now += 1
    summit.point(BAR_WINDOW, MIDDLE)
    summit.do("gallery")
    assert summit.opened == [MIDDLE]


@pytest.mark.parametrize("pinned, hidden, title, tip", [
    (True, True, "The mountain is on your taskbar", False),
    (False, True, "The mountain is behind the ^ next to the clock", True),
    (False, False, "The mountain is next to the clock", False)])
def test_it_says_where_it_is_once_the_gallery_is_closed(summit, monkeypatch, pinned, hidden, title, tip):
    said = []
    summit.tray.showMessage = lambda where, what, icon, ms: said.append((where, what))
    summit.backend.property = lambda name: {"pinned": pinned}[name]
    monkeypatch.setattr(platform_win, "tray_icon_hidden", lambda name: hidden)
    monkeypatch.setattr(app.icons, "app_icon", lambda: None)
    summit._to_say, summit._gallery_open = True, True
    summit._say_where()                                           # it would cover the gallery, and Windows' question
    assert said == []
    summit._gallery_open = False
    summit._say_where()
    summit._say_where()
    assert [w for w, _ in said] == [title] and ("Drag it onto the taskbar" in said[0][1]) is tip


def test_after_the_yes_it_says_what_the_button_does(summit):
    said = []
    summit._say_where = lambda: said.append(summit._to_say)
    summit._on_pin_answered(False)
    summit._gallery_open = True                                   # the gallery's own toast says it
    summit._on_pin_answered(True)
    assert said == []
    summit._gallery_open = False
    summit._on_pin_answered(True)
    assert said == [True]


def test_the_menu_of_the_button(summit):
    for word, _text, _glyph in taskbar.MENU:
        summit.do(word)
    assert summit.did == [(["random"], "random"), (["next"], "step"), "settings"]
    summit.do("nothing")
    assert summit.opened == []


def test_real_pixels_become_qts(monkeypatch):
    """The main screen at 125 %, one at 150 % on its right: a screen starts where its real pixels do."""
    def screen(x, y, w, h, scale):
        return SimpleNamespace(geometry=lambda: QRect(x, y, w, h), devicePixelRatio=lambda: scale)
    main, right = screen(0, 0, 1536, 864, 1.25), screen(1920, 0, 1707, 960, 1.5)
    monkeypatch.setattr(backend, "QGuiApplication",
                        SimpleNamespace(screens=lambda: [main, right], primaryScreen=lambda: main))
    assert backend._on_screen(727, 1050) == (main, QPoint(582, 840))
    assert backend._on_screen(1920 + 1500, 1410) == (right, QPoint(2920, 940))
    assert backend._on_screen(-50, 5000) == (main, None)


class Asked:
    """Windows' question, with the answers it gives when it is looked at."""
    def __init__(self, *answers):
        self.answers, self.closed = list(answers), False

    def answer(self):
        return self.answers.pop(0)

    def close(self):
        self.closed = True


@pytest.fixture
def store(lib, monkeypatch):
    """The backend of the installed app, on a Windows that lets it ask; its notices and answers are collected."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    it = backend.Backend()
    it.told, it.heard = [], []
    it.notice.connect(it.told.append)
    it.pinAnswered.connect(it.heard.append)
    it._on_taskbar_seen(True, False)
    yield it
    it.shutdown()


@pytest.mark.parametrize("answers, waited, pinned, told", [
    ((None, None, True), 5, True, "There it is. Scroll on it to change the wallpaper"),
    ((None, False), 5, False, None),                              # No, thanks
    ((False,), 0.1, False, "To pin it yourself, right-click Summit in Start"),    # Windows did not even ask
    ((None,), 601, False, None)])                                 # nobody answered
def test_the_offer_is_made_until_it_is_answered(store, monkeypatch, answers, waited, pinned, told):
    question = Asked(*answers)
    monkeypatch.setattr(taskbar, "Question", lambda: question)
    assert store.property("offerPin") and not store.property("askingToPin")
    store.pin()
    assert store.property("askingToPin")
    store._asked_at -= waited
    for _ in answers:
        store._hear()
    assert question.closed and not store.property("askingToPin") and not store.property("offerPin")
    assert store.property("pinned") is pinned and store.heard == [pinned] and store.told == ([told] if told else [])
    assert wall.settings()["offerPin"] is False                   # and not after the next start either


def test_a_yes_that_comes_after_a_no(store, monkeypatch):
    """An earlier question is still on the screen: Windows says no to the second at once, and then the user says Yes."""
    there = []
    monkeypatch.setattr(taskbar, "Question", lambda: Asked(False))
    monkeypatch.setattr(store, "look_at_taskbar", lambda: store._on_taskbar_seen(True, bool(there)))
    store.pin()
    store._asked_at -= 1.6
    for _ in range(3):
        store._hear()
    assert store.heard == [False] and not store.property("pinned")
    there.append(True)
    store._hear()
    store._hear()
    assert store.heard == [False, True] and store.property("pinned") and not store._listen.isActive()
    assert store.told == ["There it is. Scroll on it to change the wallpaper"]


def test_after_half_a_minute_of_doubt_it_stops_looking(store, monkeypatch):
    looks = []
    monkeypatch.setattr(taskbar, "Question", lambda: Asked(False))
    monkeypatch.setattr(store, "look_at_taskbar", lambda: looks.append(True))
    store.pin()
    store._asked_at -= 5
    store._hear()
    store._hear()
    store._in_doubt_until -= 31
    store._hear()
    assert looks == [True] and not store._listen.isActive()
    store._on_taskbar_seen(True, True)                            # put there by hand, some day: no word about it
    assert store.property("pinned") and store.heard == [False] and store.told == []


def test_the_offer_can_be_waved_away(store):
    store.dropPinOffer()
    assert not store.property("offerPin") and store.property("canPin") and wall.settings()["offerPin"] is False


def test_a_windows_that_refuses(store, monkeypatch):
    def refuse():
        raise PermissionError("Access is denied")
    monkeypatch.setattr(taskbar, "Question", refuse)
    store.pin()
    assert store.told == ["To pin it yourself, right-click Summit in Start"] and not store.property("offerPin")


@pytest.mark.parametrize("may_ask, there", [(False, False), (True, True)])
def test_no_offer_where_it_makes_no_sense(store, may_ask, there):
    store._on_taskbar_seen(may_ask, there)
    assert not store.property("offerPin")


def test_from_source_there_is_no_button():
    """Only the installed app has a name Windows can put on the taskbar. Asking must not fail for that."""
    assert taskbar.app_id() == ""
    assert taskbar.may_ask() in (True, False) and taskbar.pinned() is False


def test_the_finder_answers():
    """On this machine's own taskbar, if it has one: Summit from source has no button on it."""
    bar = platform_win.main_taskbar()
    if bar:
        assert ThreadPoolExecutor(1).submit(lambda: taskbar.Button("Summit.NotThere").place(bar)).result(20) is None


def test_what_may_hold_the_icon():
    """Windows' taskbar, or an always-on-top one of another make. These windows are made, never shown."""
    user32 = ctypes.WinDLL("user32")
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                       *[ctypes.c_int] * 4, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE,
                                       wintypes.LPVOID]
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    on_top, popup = 0x8, 0x80000000
    width, height = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)

    def judged(style, x, y, w, h):
        window = user32.CreateWindowExW(style, "Static", "", popup, x, y, w, h, None, None, None, None)
        try:
            return platform_win.holds_icons(window)
        finally:
            user32.DestroyWindow(window)
    assert judged(on_top, 0, height - 30, width, 30) is True          # a taskbar of another make
    assert judged(0, 0, height - 30, width, 30) is False              # any window that happens to be there
    assert judged(on_top, 0, 0, width, height) is False               # a game, a slide show
    bar = platform_win.main_taskbar()
    assert not bar or platform_win.holds_icons(bar)
