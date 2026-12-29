# Microsoft Store submission

What Partner Center asks for, ready to paste. The package comes from CI: Actions › Windows › Run workflow (the app's
identity is built in). That run builds it, then installs it on a real Windows 11, uses it and uninstalls it (the job
`installed`, `tools/check_package.ps1`). Upload `summit-wallpapers-msix` only when that job has passed.

- Store ID: 9N8ZBZV65MTP, https://apps.microsoft.com/detail/9N8ZBZV65MTP
- Package family name: MuhammadMuneeb.SummitWallpapers_wf70k0axm9a06
- The Store takes each package version once. For another package of the same Summit version, raise `REVISION` in
  `tools/build_package.py`: Summit 1.3.3 with revision 1 is package 1.3.301.

## What happened so far

**Live since the end of December 2026**, as package 1.3.301, sent on 27 December.

**Sent on 29 December 2026: package 1.3.302.** On a new PC the Library showed Windows' own icons until Summit was
started again. Qt's folder model shows the folder an app was started in when its own is missing, and the Start menu
starts apps in System32. The `installed` job had not noticed, because it made the Wallpapers folder itself before it
started the app; now it starts on a PC without one. In the same update the gallery keeps clear of a taskbar that hides
itself, and offers to pin Summit to the taskbar, because the tray icon starts out behind the ^, where few people look,
and to Windows every new version of a Store app is a new icon. No app may pin itself: the gallery's **Pin** has
Windows ask the user (`TaskbarManager`, open to every app since KB5074105 of January 2026, with no permission to apply
for). `summit_wallpapers/taskbar.py` has the details.

**21 December 2026:** 1.3.3 sent. **24 December:** refused, policy 10.6.3, for the restricted capability
`unvirtualizedResources` (writing to the real registry and AppData instead of the package's private copy). Nothing
needs it any more:

| it was there for | now |
|---|---|
| the accent colour | From 24H2 on, Windows 11 lets a package write that one key for real by itself. Microsoft documents this nowhere, so the `installed` job checks it. Before 24H2 the Store version leaves the option out. |
| Full quality | It set `JPEGImportQuality`, which made no difference when measured: wallpapers were still saved at about 85 %. Summit hands Windows a PNG instead, which it keeps lossless. |
| Spotlight off when you pick a picture | Windows does that itself when a picture is set. |
| wallpaper copies that Explorer can read | Summit names the package's own folder in full. |

The same checks found that the first package did not start once it was installed (an installed package does not search
PATH, so Qt's plugins did not find Qt), and that `wall` ran nothing. Both had worked from a folder of the same files.

Should a restricted capability ever be needed again: ask for single keys (`virtualization:ExcludedKey`), never for
everything; list every value written; and say why no Windows API can do it. Each capability's box takes 500 characters
and cuts off the rest. The notes for certification take 6,000.

## Restricted capability: runFullTrust

Submission options › "Why do you need the runFullTrust capability?" (500 characters at most):

```text
Desktop Win32 app (Python + Qt 6, MSIX) in the notification area. Full trust is needed for: its tray icon (Shell_NotifyIcon); IDesktopWallpaper (COM) to set each monitor's wallpaper; RegisterHotKey for its gallery shortcut; raw mouse input only while the pointer is on its own tray icon or taskbar button (found by UI Automation), so scrolling there changes the wallpaper; WM_SETTINGCHANGE to follow the theme. No drivers, services or admin rights. Source: github.com/VicegerentPrince/summit-desktop
```

## Notes for certification

Supplemental info › Additional Testing Information:

```text
CHANGED IN THIS PACKAGE, 1.3.302.0
Fixed: on a PC without a Pictures\Wallpapers folder, the Library tab showed icons from the Windows folder until the app was started again. It now shows the user's own pictures from the first start.
New: the gallery offers to pin the app to the taskbar ("Keep Summit on your taskbar"). Only a click on Pin asks, through TaskbarManager.RequestPinCurrentAppAsync; Windows then asks the user, and nothing is pinned without their Yes. The x removes the offer for good.
The capabilities are the same as in 1.3.301.0: internetClient and runFullTrust.

WHERE THE APP IS
Summit Wallpapers has no main window. It lives in the notification area (system tray) as a mountain icon. Starting it from the Start menu opens its wallpaper gallery above the taskbar. If you do not see the icon, it is in the hidden-icons menu (the ^ arrow next to the clock).

HOW TO TEST
1. Start Summit Wallpapers from the Start menu: the gallery opens.
2. Open the Discover tab: it shows top-rated photos from wallhaven.cc (internet needed; safe-for-work content only). Click one: it is downloaded and becomes the desktop wallpaper.
3. Click the mountain icon to open or close the gallery. Scroll the mouse wheel over it to step through your pictures; middle-click it for a random one.
4. Right-click the icon for the menu: Settings, Open the Wallpapers folder, Quit.
5. On Windows 11 from build 26100.7705 or 26200.7705 on, the gallery shows "Keep Summit on your taskbar": click Pin and answer Yes to Windows. Click the mountain on the taskbar to open or close the gallery, scroll on it to change the wallpaper, right-click it for Random wallpaper, Next wallpaper and Settings. On an older Windows the gallery does not offer this.
No account or sign-in is needed. Settings › Discover has an optional field for the user's own Alpha Coders key, which lets Discover search that site as well; everything can be tested without one.

WHAT IT CHANGES IN WINDOWS
The desktop wallpaper, and the lock screen picture with it (one switch in Settings stops that). One option changes something else, and it is off until the user turns it on in Settings: "Accent colour from each wallpaper" sets the user's accent colour, on Windows 11 24H2 and later. Turning it off puts the previous colour back. The app writes no policies and nothing under HKEY_LOCAL_MACHINE, and installs no services or scheduled tasks.

UNINSTALLING
Windows removes everything the app stored. The pictures the user downloaded stay in Pictures\Wallpapers.

Support: https://github.com/VicegerentPrince/summit-desktop/issues
Source code (GPL-3.0): https://github.com/VicegerentPrince/summit-desktop/tree/main/windows
```

## Store listing

- **Privacy policy URL:** https://github.com/VicegerentPrince/summit-desktop/blob/main/windows/PRIVACY.md
  (the listing of 1.3.301 still names the branch `windows-wallpapers`: delete that branch once 1.3.302 is live, not
  before, or the link in the Store is dead)
- **Category:** Personalization › Wallpaper + lock screens
- **Short description:**

  ```text
  A glass wallpaper gallery in your notification area: your own pictures plus endless top-rated 4K photos.
  ```

- **Description:**

  ```text
  Summit Wallpapers puts a glass wallpaper gallery behind the mountain in your notification area.

  - Your library: every picture in Pictures\Wallpapers. Drop one in and it shows up.
  - Discover: the most liked pictures on Wallhaven, in 31 topics or by search. 4K first, then smaller ones: down to 1440p on a 4K screen. Safe for work only. With a free key of your own it searches Alpha Coders too.
  - Click a picture and it is your desktop and lock screen. Scroll on the tray icon to step through your pictures; middle-click for a random one; a shortcut (Win+Ctrl+W by default) opens the gallery.
  - On Windows 11, pin the mountain to your taskbar: click it for the gallery, scroll on it to change the wallpaper.
  - Change automatically: every hour, every day or each time you sign in, from your library or a new top-rated photo each time.
  - Favourite pictures, or never show one again. Several screens: a picture per screen.
  - Optional: the accent colour from each wallpaper, checked for readable contrast in dark and light mode (Windows 11 24H2 and later).
  - Optional: full quality, which stops Windows recompressing your wallpapers.

  Free and open source (GPL-3.0). No ads, no account, no telemetry. Pictures in Discover belong to the people who made them.
  ```

- **What's new in this version:**

  ```text
  - New on Windows 11: keep Summit on your taskbar. Click Pin in the gallery, and say Yes when Windows asks. Click the mountain there for the gallery, scroll on it to change the wallpaper, right-click it for more.
  - Your Library shows your own pictures from the very first start. On a new PC it could show Windows' own icons until Summit was started again.
  - The gallery opens at once when you click Summit in Start or on the taskbar.
  - If your taskbar hides itself, the gallery opens above the place where it comes up.
  - Scrolling changes the wallpaper only while the pointer is on the mountain, not when another window covers it.
  - Pictures with a # or a % in their name work everywhere in the gallery.
  - A picture that is still being copied into the folder appears as soon as it is there.
  ```

- **Search terms:** 4k wallpapers, wallpaper, wallhaven, wallpaper changer, lock screen, accent color, desktop background
  (the Keywords box takes one word at a time, and only when Enter comes a second or two after typing. One that Microsoft
  suggests must be clicked in its list. After saving, open the page again and look: 1.3.301 went out without any)
