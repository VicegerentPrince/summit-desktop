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
Desktop Win32 app (Python + Qt 6, packaged as MSIX) that lives in the notification area. Full trust is needed for: its tray icon (Shell_NotifyIcon); IDesktopWallpaper (COM) to set each monitor's wallpaper; RegisterHotKey for its gallery shortcut; raw mouse input only while the pointer is over its own tray icon, so scrolling there changes the wallpaper; WM_SETTINGCHANGE to follow wallpaper and theme changes. No drivers, services or admin rights. Source: github.com/VicegerentPrince/summit-desktop
```

## Notes for certification

Supplemental info › Additional Testing Information:

```text
CHANGED SINCE THE REPORT OF 24 DECEMBER 2026 (policy 10.6.3, unvirtualizedResources)
We removed unvirtualizedResources. The package now declares internetClient and runFullTrust only, and leaves Windows' virtualization of its registry and AppData writes as it is. Please test this package, 1.3.301.0: it also fixes a fault that could keep the installed app from starting.

WHERE THE APP IS
Summit Wallpapers has no main window. It lives in the notification area (system tray) as a mountain icon. Starting it from the Start menu opens its wallpaper gallery above the taskbar. If you do not see the icon, it is in the hidden-icons menu (the ^ arrow next to the clock).

HOW TO TEST
1. Start Summit Wallpapers from the Start menu: the gallery opens.
2. Open the Discover tab: it shows top-rated photos from wallhaven.cc (internet needed; safe-for-work content only). Click one: it is downloaded and becomes the desktop wallpaper.
3. Click the mountain icon to open or close the gallery. Scroll the mouse wheel over it to step through your pictures; middle-click it for a random one.
4. Right-click the icon for the menu: Settings, Open the Wallpapers folder, Quit.
No account or sign-in is needed.

WHAT IT CHANGES IN WINDOWS
The desktop wallpaper, and the lock screen picture with it (one switch in Settings stops that). One option changes something else, and it is off until the user turns it on in Settings: "Accent colour from each wallpaper" sets the user's accent colour, on Windows 11 24H2 and later. Turning it off puts the previous colour back. The app writes no policies and nothing under HKEY_LOCAL_MACHINE, and installs no services or scheduled tasks.

UNINSTALLING
Windows removes everything the app stored. The pictures the user downloaded stay in Pictures\Wallpapers.

Support: https://github.com/VicegerentPrince/summit-desktop/issues
Source code (GPL-3.0): https://github.com/VicegerentPrince/summit-desktop/tree/windows-wallpapers/windows
```

## Store listing

- **Privacy policy URL:** https://github.com/VicegerentPrince/summit-desktop/blob/windows-wallpapers/windows/PRIVACY.md
  (the branch is merged; change `windows-wallpapers` to `main` with the next submission. Until that is live, keep the
  branch: without it the link is dead, and the Store asks for one that works)
- **Category:** Personalization › Wallpaper + lock screens
- **Short description:**

  ```text
  A glass wallpaper gallery in your notification area: your own pictures plus endless top-rated 4K photos.
  ```

- **Description:**

  ```text
  Summit Wallpapers puts a glass wallpaper gallery behind the mountain in your notification area.

  - Your library: every picture in Pictures\Wallpapers. Drop one in and it shows up.
  - Discover: top-rated photos from Wallhaven by topic or search, at your screen's resolution and never below 4K. Safe for work only.
  - Click a picture and it is your desktop and lock screen. Scroll on the tray icon to step through your pictures; middle-click for a random one; a shortcut (Win+Ctrl+W by default) opens the gallery.
  - Change automatically: every hour, every day or each time you sign in, from your library or a new top-rated photo each time.
  - Favourite pictures, or never show one again. Several screens: a picture per screen.
  - Optional: the accent colour from each wallpaper, checked for readable contrast in dark and light mode (Windows 11 24H2 and later).
  - Optional: full quality, which stops Windows recompressing your wallpapers.

  Free and open source (GPL-3.0). No ads, no account, no telemetry. Photos in Discover belong to their photographers on Wallhaven.
  ```

- **Search terms:** 4K wallpapers, wallpaper, wallhaven, wallpaper changer, lock screen, accent color, desktop background
