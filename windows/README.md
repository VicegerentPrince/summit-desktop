# Summit Wallpapers for Windows

**A glass wallpaper gallery in your notification area.** Your own pictures, plus endless top-rated ones
from Wallhaven, 4K first. Click one and it is your desktop and lock screen. Free and open source, with no ads, no account
and no telemetry.

<p><a href="https://apps.microsoft.com/detail/9N8ZBZV65MTP">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://get.microsoft.com/images/en-us%20light.svg">
    <img src="https://get.microsoft.com/images/en-us%20dark.svg" width="200" alt="Download Summit Wallpapers from the Microsoft Store">
  </picture>
</a></p>

![The gallery on Windows 11: Discover's photos as cards on clear glass](docs/clear-discover.webp)

This is the wallpaper gallery from [Summit](../README.md), a glass desktop for KDE Plasma, running on Windows
10 and 11. It is the same gallery: Windows takes its QML straight from the Plasma widget at build time.

| Float | Stage |
|:--:|:--:|
| ![Float: pictures edge to edge, the glass controls floating over them](docs/float-discover.webp) | ![Stage: the picture under the pointer fills the gallery, a shelf of pictures below](docs/stage-discover.webp) |

## What it does

- **Click the mountain in the tray** and the gallery pours out of it, above the taskbar. Click a picture to
  use it. Esc or a click anywhere else puts it away. Three looks: Float, Clear and Stage.
- **Scroll on the tray icon** for the next or previous wallpaper, without opening anything. **Middle-click** for
  a random one. **Win+Ctrl+W** opens the gallery from anywhere. If another app holds that shortcut, Summit picks
  a free one; Settings shows which, and lets you choose your own.
- **Or keep the mountain on your taskbar.** The gallery offers it, and Windows asks you to confirm. Click it there for
  the gallery, scroll on it to change the wallpaper, right-click it for Random, Next and Settings.
- **Library** is the Wallpapers folder in your Pictures. Drop any picture in and it shows up.
- **Discover** pages through the most liked pictures on Wallhaven, in 31 topics or by search. 4K comes first, then
  smaller ones: down to 1440p on a 4K screen, down to your screen's own size on a smaller one. Safe for work only:
  Wallhaven is asked for nothing else, and pictures whose tags say otherwise are left out.
- **Alpha Coders too, if you like:** with a free key of your own (Settings › Discover), Discover searches it once
  Wallhaven has shown everything. It gives apps family-friendly pictures only, and Summit checks their tags and
  descriptions as well.
- **The lock screen follows the desktop**, with no admin rights needed.
- **Change automatically:** every hour, every day or at each sign-in. It picks from your library, or brings a new
  top-rated photo each time, like Windows Spotlight but from pictures you choose and with no tips. The last 30
  new photos are kept.
- **Accent colour from each wallpaper** (off by default):
  - picked in a perceptual colour space, scored like Android's Material You
  - checked so that text on it meets WCAG AA in dark and in light mode
  - turning it off brings back the accent you had
  - in the Store version, for Windows 11 24H2 and later
- **Full quality:** Windows saves every wallpaper as a JPEG at about 85 %, which shows as blur and banding. One switch
  hands it a lossless PNG made for your screen instead, and that it leaves alone.
- **Light at rest.** In the tray it used no measurable processor time over a minute (under 0.03 % of one core)
  and about 100 MB of memory, measured on a Windows 11 laptop. The gallery lets go of its pictures two minutes
  after it closes. Motion follows Windows' Animation effects setting, or your own choice in Settings.

![Settings, laid out like Windows 11's own](docs/settings.webp)

## Why you can trust it

- **Open source** (GPL-3.0): every line is in this folder.
- **No ads, no account, no telemetry.** It goes online only for Discover, for the pictures you download, and for
  "Change automatically › New from Discover".
- **Every program file it runs is signed**, by Microsoft, the Python Software Foundation or The Qt Company.
  That is why Windows' Smart App Control, which blocks unsigned programs outright, lets it run.
- **When it takes over from Windows Spotlight** on your desktop, it says so once, and where to turn Spotlight
  back on.

## Get it

Free from the [Microsoft Store](https://apps.microsoft.com/detail/9N8ZBZV65MTP), for Windows 11 and for Windows 10
version 2004 or later. The Store keeps it up to date, and it needs no admin rights. On the first start Summit:

- opens the gallery, and fetches 12 top-rated photos if your library is empty
- offers you a button on the taskbar
- starts with Windows from then on (one switch in Settings to stop)
- says in a notification where to find it

Windows lets no app put itself on the taskbar, and puts new tray icons behind the ^ next to the clock. To keep the
mountain in sight, click **Pin** in the gallery and say Yes to Windows. Or drag the tray icon out from behind the ^. On a
Windows without the updates of 2026, right-click Summit Wallpapers in Start and choose Pin to taskbar.

### From a terminal

The Store version comes with a `wall` command:

```powershell
wall next               # or prev, random, daily
wall fetch -n 8 aurora  # 8 new photos, by any search words
wall accent on          # or off, status
```

`wall` on its own lists everything it does.

### From source

1. Install [Python 3.13 from python.org](https://www.python.org/downloads/windows/) and
   [uv](https://docs.astral.sh/uv/). Take Python from python.org: its files are signed, so Smart App Control allows
   them, and unlike the Store's Python it does not keep writes to AppData and the registry to itself.
2. In PowerShell:
   ```powershell
   git clone https://github.com/VicegerentPrince/summit-desktop
   cd summit-desktop\windows
   uv venv --python "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe"
   uv sync
   .venv\Scripts\pythonw.exe summit-wallpapers.pyw
   ```

Only one Summit runs at a time, so quit the Store version first. `wall` is `uv run python -m summit_wallpapers.wall`
here. With Smart App Control on, use `python -m …` rather than the `.exe` launchers uv generates: those are unsigned
and get blocked.

## Remove it

1. If you turned on **Accent colour from each wallpaper**, turn it off in Settings: your own accent comes back.
2. Uninstall Summit Wallpapers in Windows' Settings › Apps. Windows deletes its settings, thumbnails and logs with it.
   Your pictures stay in `Pictures\Wallpapers`.

From source, turn off **Start with Windows** and quit from the tray icon instead. Then delete this folder,
`%APPDATA%\Summit` (settings) and `%LOCALAPPDATA%\Summit` (thumbnails and logs).

## How it is built

| file | what |
|---|---|
| `assemble.py` | stages the Plasma widget's gallery (`widgets-panel/wallpapers/contents/ui`), with its KDE imports pointed at `Summit.Kit` |
| `summit_wallpapers/qml/Summit/Kit/` | the few Kirigami and Plasma types the gallery uses, for Windows; Fluent icons |
| `summit_wallpapers/qml/` | `Main.qml` and `Popup.qml` (ports of the widget's), `Settings.qml` |
| `summit_wallpapers/wall.py` | the widget's `wall`: the library, downloads, thumbnails, the OKLab accent picker |
| `summit_wallpapers/platform_win.py`, `lockscreen.py` | Windows itself: IDesktopWallpaper, the lock screen (WinRT), accent registry, raw input, the hotkey |
| `summit_wallpapers/backend.py`, `app.py` | what the QML asks for; the tray icon and everything around it |
| `summit_wallpapers/start.py`, `taskbar.py` | one copy at a time, and a fast hand-over to it; the button on the taskbar |
| `tests/` | `uv run python -m pytest` |
| `tools/render.py` | draws the gallery off-screen, for checks and these screenshots |
| `tools/build_package.py`, `check_package.ps1` | the Microsoft Store package; and a test that installs it on a real Windows 11, uses it and uninstalls it |

The Plasma widget is never changed for Windows. If the gallery starts using something `Summit.Kit` does not
provide, `assemble.py` stops, and a test fails when the gallery asks for an icon with no Windows glyph.

## Credits

- Glass after **Liquid Glass** by Jack Faith ([jaxparrow07](https://github.com/jaxparrow07/liquidglass-kde-widgets)), GPL-3.0.
- Icons: [Fluent UI System Icons](https://github.com/microsoft/fluentui-system-icons) by Microsoft, MIT
  (`summit_wallpapers/qml/Summit/Kit/FLUENT-LICENSE`).
- Pictures in Discover come from [Wallhaven](https://wallhaven.cc) and, with your key,
  [Alpha Coders](https://alphacoders.com), and each belongs to the person who made it. The
  screenshots show them over *Mountain* by Andy Betts, a wallpaper from KDE Plasma, CC BY-SA 4.0.
- Licence: GNU General Public License 3.0, as the rest of Summit.
