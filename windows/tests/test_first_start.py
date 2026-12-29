"""A PC that has never seen Summit: no Wallpapers folder, and Windows starts the app in System32, as Start does.

Qt's folder model shows the folder the app was started in when its own is missing, and does not notice when that one
is made later: the library then showed Windows' own icons until Summit was started again. Each case runs in a process
of its own, because where a process stands, and what it finds when the gallery loads, are the point."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent

SCRIPT = r'''
import json, os, sys, time
sys.path[:0] = [r"%(windows)s", r"%(tests)s"]
from summit_wallpapers import wall
wall.LOCAL, wall.LIB, wall.THUMBS = r"%(root)s\Local", r"%(root)s\Pictures\Wallpapers", r"%(root)s\Local\Cache\wallpapers"
wall.SETTINGS, wall.STATE = r"%(root)s\settings.json", r"%(root)s\Local\State\wallpaper"
from PySide6.QtCore import QUrl
from PySide6.QtGui import QColor, QImage
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent, QQmlExpression, qmlRegisterSingletonInstance
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication
import assemble
from test_qml_load import QuietBackend

QQuickStyle.setStyle("FluentWinUI3")
app = QApplication([])
qml = assemble.stage(__import__("pathlib").Path(r"%(root)s\qml"))


def picture(folder, name):
    os.makedirs(folder, exist_ok=True)
    img = QImage(64, 36, QImage.Format_RGB32)
    img.fill(QColor("teal"))
    assert img.save(os.path.join(folder, name))


# System32 has dozens of pictures; this stands in for it, with one of each kind the gallery looks for
picture(r"%(root)s\System32", "@WindowsHelloFaceToastIcon.png")
picture(r"%(root)s\System32", "wallpaper of Windows.jpg")
os.chdir(r"%(root)s\System32")
%(before)s
wall.prepare_folders()                       # what app.py does before the gallery loads
backend = QuietBackend()
qmlRegisterSingletonInstance(QuietBackend, "Summit.Native", 1, 0, "Backend", backend)
engine = QQmlApplicationEngine()
engine.addImportPath(str(qml))
engine.load(QUrl.fromLocalFile(str(qml / "Main.qml")))
root = engine.rootObjects()[0]


def ask(js):
    return QQmlExpression(engine.rootContext(), root, js).evaluate()[0]


def seen():
    """What the library shows, once it has settled."""
    last, since = None, time.time()
    while time.time() - since < 0.8:
        app.processEvents()
        time.sleep(0.01)
        now = ask("Array.from({length: files.count}, (_, i) => files.get(i, 'fileName')).sort().join()")
        if now != last:
            last, since = now, time.time()
    return [n for n in last.split(",") if n]


answers = []
%(steps)s
backend.shutdown()
print("ANSWERS" + json.dumps(answers))
'''


def run(tmp_path, steps: str, before: str = "") -> list:
    code = SCRIPT % {"windows": HERE.parent, "tests": HERE, "root": tmp_path, "steps": steps, "before": before}
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=90,
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    lines = [x for x in done.stdout.splitlines() if x.startswith("ANSWERS")]
    assert lines, done.stderr[-3000:]
    return json.loads(lines[0][len("ANSWERS"):])


def test_the_first_start_shows_your_folder_and_nothing_of_windows(tmp_path):
    first, folder, later = run(tmp_path, '''
answers.append(seen())
answers.append(os.path.isdir(wall.LIB) and os.path.isdir(wall.THUMBS))
picture(wall.LIB, "mine.png")                # it shows up by itself: no restart
answers.append(seen())
''')
    assert first == [] and folder is True and later == ["mine.png"]


def test_thumbnails_made_in_the_first_session_are_used(tmp_path):
    before, after = run(tmp_path, '''
seen()
answers.append(ask("Object.keys(thumbSet).join()"))
picture(wall.THUMBS, "mine.jpg")
seen()
answers.append(ask("Object.keys(thumbSet).join()"))
''')
    assert before == "" and after == "mine"


def test_a_folder_deleted_and_made_again_is_noticed_at_the_next_opening(tmp_path):
    assert run(tmp_path, '''
picture(wall.LIB, "before.png")
answers.append(seen())
import shutil
shutil.rmtree(wall.LIB)
backend._work(["size"], "size")              # any command looks: nothing there, and still nothing of Windows
answers.append(seen())
picture(wall.LIB, "after.png")
backend._work(["size"], "size")
answers.append(seen())
''') == [["before.png"], [], ["after.png"]]


def test_a_folder_windows_will_not_let_us_make_shows_nothing(tmp_path):
    """Controlled folder access, say: a file stands where Pictures should be, so the folder cannot be made."""
    shown, folder = run(tmp_path, '''
answers.append(seen())
answers.append(backend.property("libraryModel") == backend.property("ownFolder"))
''', before='open(r"%s", "w").close()' % (tmp_path / "Pictures"))
    assert shown == [] and folder is True


def test_a_picture_may_be_called_anything(tmp_path):
    """The glass behind the gallery shows it, the ring finds it in the library, and its thumbnail loads."""
    names = ["plain", "Nature #12", "100% mine", "50%25 off", "Straße [1] & Söhne; größer"]
    answers = run(tmp_path, f"names = {names!r}" + '''
for n in names:
    picture(wall.LIB, n + ".png")
    picture(wall.THUMBS, n + ".jpg")
seen()
component = QQmlComponent(engine)
component.setData(b"import QtQuick; Image { asynchronous: false }", QUrl())
image = component.create()


def loads(address):
    image.setProperty("source", address)
    return image.property("implicitWidth") == 64


for n in names:
    root.setProperty("current", "/" + os.path.join(wall.LIB, n + ".png").replace(os.sep, "/"))
    answers.append([n, loads(ask("fileUrl(current)")), ask("files.indexOf(fileUrl(current)) >= 0"),
                    loads(ask("thumbs + encodeURIComponent(%s) + '.jpg'" % json.dumps(n)))])
''')
    assert answers == [[n, True, True, True] for n in names]


@pytest.mark.parametrize("name", ["Pictures #1 & 50% more", "50%25", "Bilder für Ümläute", "图片"])
def test_any_folder_name_works(tmp_path, name):
    assert run(tmp_path, '''
picture(wall.LIB, "mine.png")
answers.append(seen())
''', before=f'wall.LIB = os.path.join(r"{tmp_path}", {name!r}, "Wallpapers")') == [["mine.png"]]
