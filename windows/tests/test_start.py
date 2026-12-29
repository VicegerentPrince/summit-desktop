"""Summit runs once: a start while it runs hands over to the copy that does, and two starts together make one."""
import subprocess
import sys
import time
from pathlib import Path

import pytest

from summit_wallpapers import start

WINDOWS = Path(__file__).resolve().parent.parent

# one copy: says whether it is the first, and if so takes messages for as long as it is told, as the app does
COPY = r'''
import sys, time
sys.path.insert(0, r"%s")
from summit_wallpapers import start
start.SERVER = sys.argv[1]
if not start.first(sys.argv[2]):
    print("handed over")
    sys.exit()
time.sleep(float(sys.argv[4]))                    # loading Qt and the gallery
from PySide6.QtCore import QCoreApplication, QTimer
from PySide6.QtNetwork import QLocalServer
app, server, got = QCoreApplication([]), QLocalServer(), []
def take():
    socket = server.nextPendingConnection()
    socket.waitForReadyRead(400)
    got.append(bytes(socket.readAll()).decode())
server.newConnection.connect(take)
server.listen(start.SERVER)
QTimer.singleShot(int(1000 * float(sys.argv[3])), app.quit)
app.exec()
print("ran and heard", *sorted(got))
''' % WINDOWS


def copy(name, message, runs_for=2.0, loads_for=0.0):
    return subprocess.Popen([sys.executable, "-c", COPY, name, message, str(runs_for), str(loads_for)],
                            stdout=subprocess.PIPE, text=True)


def said(process) -> str:
    return process.communicate(timeout=40)[0].strip()


@pytest.fixture
def name(request):
    return f"SummitTest-{request.node.name}-{time.time_ns()}"


def test_a_start_while_it_runs_hands_over(name):
    running = copy(name, "gallery", runs_for=4)
    time.sleep(2)
    assert [said(copy(name, "settings")), said(copy(name, "random"))] == ["handed over", "handed over"]
    assert said(running) == "ran and heard random settings"


def test_several_starts_together_make_one_copy(name):
    """A double click on the button, while Summit does not run yet and takes a second to load."""
    answers = sorted(said(p) for p in [copy(name, "gallery", runs_for=2, loads_for=1) for _ in range(4)])
    assert answers == ["handed over"] * 3 + ["ran and heard gallery gallery gallery"]


def test_a_copy_that_ends_leaves_the_place_to_the_next(name):
    """It ends without ever having taken a message: the next start does not wait for it any longer than that."""
    script = ("import sys, time; sys.path.insert(0, sys.argv[1]); from summit_wallpapers import start; "
              "start.SERVER = sys.argv[2]; print(start.first('x'), flush=True); time.sleep(1)")
    ending = subprocess.Popen([sys.executable, "-c", script, str(WINDOWS), name], stdout=subprocess.PIPE, text=True)
    assert ending.stdout.readline().strip() == "True"
    assert said(copy(name, "gallery", runs_for=0.2)) == "ran and heard"


def test_when_it_was_started():
    """On the clock of every other program: what this process sees just before and after starting another one."""
    code = "import sys; sys.path.insert(0, sys.argv[1]); from summit_wallpapers import start; import time; time.sleep(1); " \
           "print(start.started())"
    before = time.monotonic()
    process = subprocess.Popen([sys.executable, "-c", code, str(WINDOWS)], stdout=subprocess.PIPE, text=True)
    after = time.monotonic()
    assert before - 0.1 < float(said(process)) < after + 0.6      # (in a virtual environment, one Python starts another)


@pytest.mark.parametrize("args, packaged, at_sign_in, message, runs_with", [
    ([], False, False, "gallery", []),                                          # from source: just the tray icon
    (["--background"], False, False, "nothing", ["--background"]),
    ([], True, False, "gallery", ["--gallery"]),                                # Start, or a click on the button
    ([], True, True, "nothing", ["--background"]),
    (["--random"], True, False, "random", ["--random"]),                        # the menu of the button
    (["--settings"], True, False, "settings", ["--settings"])])
def test_what_a_start_asks_for(monkeypatch, args, packaged, at_sign_in, message, runs_with):
    monkeypatch.setattr(start, "started", lambda: 1234.5678)
    from summit_wallpapers import app, package
    asked, ran = [], []
    monkeypatch.setattr(start, "is_packaged", lambda: packaged)
    monkeypatch.setattr(package, "started_at_sign_in", lambda: at_sign_in)
    monkeypatch.setattr(app, "main", lambda argv: ran.append(argv[1:]) or 0)
    monkeypatch.setattr(start, "first", lambda m: asked.append(m) or True)
    assert start.main(["summit", *args]) == 0 and (asked, ran) == ([message + " 1234.568"], [runs_with])
    monkeypatch.setattr(start, "first", lambda m: False)                        # another copy runs
    assert start.main(["summit", *args]) == 0 and len(ran) == 1
