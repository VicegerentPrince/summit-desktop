# Microsoft Store submission

What Partner Center asks for, ready to paste. The package comes from CI: Actions › Windows › Run workflow (the app's identity is built in).

- Store ID: 9N8ZBZV65MTP, https://apps.microsoft.com/detail/9N8ZBZV65MTP
- Package family name: MuhammadMuneeb.SummitWallpapers_wf70k0axm9a06

## Restricted capability: unvirtualizedResources

Paste in Submission › Packages › "Why do you need the unvirtualizedResources capability?":

```text
Summit Wallpapers is a wallpaper and personalization app. Besides setting the wallpaper (IDesktopWallpaper) and
the lock screen picture (Windows.System.UserProfile.LockScreen), it offers three options that change the user's
own Windows settings when the user turns them on in the app's Settings:

1. "Accent colour from each wallpaper" writes the user's accent colour (HKCU\Software\Microsoft\Windows\
   CurrentVersion\Explorer\Accent and HKCU\Software\Microsoft\Windows\DWM) and turns Windows' automatic accent
   off; turning the option off restores the exact values saved before.
2. "Full quality" sets HKCU\Control Panel\Desktop\JPEGImportQuality to 100, so Windows stops recompressing
   wallpapers to 85 % JPEG quality.
3. When the user picks a picture while Windows Spotlight is the background, the app sets Settings ›
   Personalization › Background to "Picture" (HKCU\...\Explorer\Wallpapers\BackgroundType), as Settings does.

With registry write virtualization these writes would go to the package's private copy and have no effect, so
the options would silently do nothing. File system write virtualization is disabled so that converted wallpaper
copies the app writes to %LOCALAPPDATA%\Summit are visible to Windows (Explorer) when it shows them. The app
writes nowhere else outside its own data. All of it is open source (GPL-3.0):
https://github.com/VicegerentPrince/summit-desktop/tree/main/windows
```

## Store listing

- **Privacy policy URL:** https://github.com/VicegerentPrince/summit-desktop/blob/main/windows/PRIVACY.md
  (live once the branch is merged into main)
- **Category:** Personalization
- **Short description:**

  ```text
  A glass wallpaper gallery in your notification area: your own pictures plus endless top-rated 4K photos.
  ```

- **Description:**

  ```text
  Summit Wallpapers puts a glass wallpaper gallery behind the mountain in your notification area.

  - Your library: every picture in Pictures\Wallpapers. Drop one in and it shows up.
  - Discover: top-rated photos from Wallhaven by topic or search, at your screen's resolution and never below 4K. Safe for work only.
  - Click a picture and it is your desktop and lock screen. Scroll on the tray icon to step through your pictures; middle-click for a random one; Win+Ctrl+W opens the gallery.
  - Change automatically: every hour, every day or at sign-in, from your library or a new top-rated photo each time.
  - Favourite pictures, or never show one again. Several screens: a picture per screen.
  - Optional: the accent colour from each wallpaper, checked for readable contrast in dark and light mode.
  - Optional: full quality: stops Windows recompressing your wallpapers.

  Free and open source (GPL-3.0). No ads, no account, no telemetry. Photos in Discover belong to their photographers on Wallhaven.
  ```

- **Screenshots:** `windows/docs/*.webp` at full size come from `uv run python tools/render.py OUT --settings`
  (PNG, 1205 x 830 or larger).
- **Search terms:** wallpaper, wallhaven, 4K wallpapers, lock screen, accent colour
