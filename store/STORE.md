# KDE Store listings

The eight products for https://store.kde.org, with every field of the add form
(https://store.kde.org/product/add). All eight are live. Build the files with `store/build.sh` (they land in `dist/`); the pictures are in `store/images/`.

The same for every product:
- **Version:** `1.3.4`. Summit Desktop and Summit Wallpapers have the 1.3.4 file: 1.3.2, 1.3.3 and 1.3.4
  changed only the Wallpapers widget. The other six still carry 1.3.0 (1.3.1 changed only the terminal).
- **Link to Source/Code** and **Link to your product homepage:** https://github.com/VicegerentPrince/summit-desktop
- **Product Logo:** a picture of the product, listed for each one below. Plasma's "Get New" windows use it
  as the thumbnail. The page itself opens on the first gallery picture, so that one shows the product in use.
- **Tags:** at most 5; the store refuses a sixth.
- **Files:** after saving, upload the file under Files, tick the terms box, and set its version to match.
  A Plasma style's file also asks which Plasma it is for: Plasma 6.
- **Plasma version**, wherever the form asks: 6
- **Credit for CC-BY licenses**, Facebook, X: leave empty

The store has no summary field. Its lists show the start of the description, so each description below
opens with a sentence that stands on its own.

**Original or Modification** follows the store's rule. "Original" needs 60 to 70% of the work to be
your own. Vitals, Claude Usage, Projects and GitHub are modifications, because their glass is Jack Faith's
component. Summit Glass changes one value in Breeze, which is under the store's 5% mark, so that field
stays blank.

---

## 1. Summit Desktop

- **Category:** Various Plasma 6 Improvements
- **File:** `summit-desktop-1.3.4.tar.gz`
- **Original or Modification:** Original
- **Licence:** GPLv3
- **Tags:** plasma6, dotfiles, kitty, zsh, glass
- **Store page:** https://store.kde.org/p/2377643
- **Logo:** summit-desktop.jpg
- **Pictures:** summit-desktop.jpg, summit-terminal.png, second-screen.jpg, wallpapers-gallery.jpg, glass-panel-before-after.png

**Description:**

```text
A fast, glassy Plasma 6 desktop and terminal: Liquid Glass widgets, accent colours taken from your wallpaper, and a kitty + zsh setup that opens in 5 ms.

The complete Summit setup in one download: desktop, panel, widgets, terminal, shell, editor and tool themes. Everything installs for your user only (no root), can be re-run safely, and backs up anything it replaces.

Desktop
- Liquid Glass clock, calendar, weather, music and timer widgets by Jack Faith (jaxparrow07), installed from his GitHub at a pinned version with fixes and new features: the clock no longer redraws at 60 fps (23% of a CPU core down to under 1%), the music widget uses a quarter of the CPU and goes quiet when nothing is playing, the timer's wheels melt into a ring when you press Play, and the glass no longer turns black after login.
- More cards in the same glass: Vitals (pick your figures: CPU, GPU, memory, swap, disk), Claude Usage (Claude Code plan limits), Projects (your latest git projects), GitHub (builds, pull requests, what needs you) and a Wallpapers gallery for the panel or the desktop with endless Wallhaven pictures, 4K first, in 31 topics or by search.
- Every card moves only when something changes, so a card at rest costs nothing. Clear Liquid or soft Frosted glass, with sliders, on each card's Appearance page.
- The accent colour follows your wallpaper, picked in a perceptual colour space and checked for readable contrast (WCAG AA) in your colour scheme.
- Summit colour scheme, Summit Glass panel, Papirus icons with teal folders, Bibata cursor, Inter and JetBrains Mono.

Terminal
- kitty with a welcome card (your wallpaper, your three latest projects, a tip), tabs with program icons and rounded split panes.
- zsh with Powerlevel10k, fuzzy Tab completion with previews, atuin history, zoxide, autosuggestions and syntax highlighting, tuned so the prompt appears in about 5 ms and a typo answers instantly.
- Matching themes for bat, git diffs (delta), lazygit, yazi, btop, tmux, eza, nano, fzf, tldr, glow, Neovim, Kate, VS Code and Cursor.

Install: unpack, then run ./install.sh --layout (see README.md for the one dnf line it needs on Fedora). Built and tested on Fedora 44 with Plasma 6.7 (Wayland); other distributions should work with their own package names.

Credits
- Liquid Glass widgets and the glass effect: Jack Faith (jaxparrow07), https://github.com/jaxparrow07/liquidglass-kde-widgets (GPL-3.0). His widgets are on this store too, https://store.kde.org/u/jaxparrow07, and you can support him at https://ko-fi.com/devrinth
- Inter Display, included for the glass widgets: Rasmus Andersson, SIL Open Font License.
- Wallpapers come from https://wallhaven.cc and, with a key of your own, https://alphacoders.com, and belong to the people who made them; none are included.
- Summit Glass is based on Breeze by the KDE Visual Design Group (LGPL).

Source and issues: https://github.com/VicegerentPrince/summit-desktop
```

---

## 2. Summit Vitals

- **Category:** Plasma 6 Monitoring
- **File:** `summit-vitals-1.3.4.plasmoid`
- **Original or Modification:** Modification
- **Licence:** GPLv3
- **Tags:** plasma6, widget, plasmoid, system-monitor, glass
- **Store page:** https://store.kde.org/p/2377656
- **Logo:** vitals-card.png
- **Pictures:** widgets-on-desktop.jpg, vitals-card.png, vitals-settings.png

**Description:**

```text
A calm system card in the Liquid Glass style: pick three figures from CPU, GPU, memory, swap and free disk, with network speed, temperatures and battery below, on thin bars that turn amber and red only when something needs attention. Reads Plasma's own system monitor service every two seconds, and numbers move only when they change, so it stays light.

- A Readings page chooses what the card shows, and which graphics card it reads on a laptop with two.
- A dedicated GPU that is asleep reads Off: the card never wakes it to take a reading.
- Resizable; the layout scales with the card.
- Appearance settings for the glass: clear Liquid or soft Frosted, tint, blur and refraction, solid, light or dark.
- Inter Display is included, so it looks the same on any system.

The glass is Liquid Glass by Jack Faith (jaxparrow07), used under GPL-3.0: https://github.com/jaxparrow07/liquidglass-kde-widgets. His clock, calendar, weather and music widgets are on this store: https://store.kde.org/u/jaxparrow07. Inter Display is by Rasmus Andersson (SIL Open Font License). Part of Summit: https://github.com/VicegerentPrince/summit-desktop
```

---

## 3. Summit Claude Usage

- **Category:** Plasma 6 Monitoring
- **File:** `summit-claude-usage-1.3.4.plasmoid`
- **Original or Modification:** Modification
- **Licence:** GPLv3
- **Tags:** plasma6, widget, claude, claude-code, glass
- **Store page:** https://store.kde.org/p/2383397
- **Logo:** claude-card.png
- **Pictures:** widgets-on-desktop.jpg, claude-card.png

**Description:**

```text
Shows how much of your Claude plan's weekly allowance and 5-hour window you have used, and when each resets, with bars that turn amber at 70% and red at 90% (both set on its Readings page). On a plan without a 5-hour limit, such as a verified Ultra account, the week fills the card.

Several Claude accounts? With cca (https://github.com/VicegerentPrince/claude-code-accounts) the card shows every account: scroll over it for the next one, or make it taller for a list. Its settings pick the layout and which account stays on top.

How it gets the numbers: Claude Code passes its plan limits to its status line. The widget includes a status line script that shows model, folder, git branch, context and limits in Claude Code, and saves the figures to ~/.cache/summit/claude-usage.json for the card. Nothing is fetched from the network and no credentials are read.

Setup: right-click the card › Configure › Setup, copy the snippet into ~/.claude/settings.json. Needs Claude Code and jq.

Not affiliated with or endorsed by Anthropic. The glass is Liquid Glass by Jack Faith (jaxparrow07), used under GPL-3.0: https://github.com/jaxparrow07/liquidglass-kde-widgets. His own widgets are on this store: https://store.kde.org/u/jaxparrow07. Inter Display is by Rasmus Andersson (SIL Open Font License). Part of Summit: https://github.com/VicegerentPrince/summit-desktop
```

---

## 4. Summit Projects

- **Category:** Plasma 6 Applets
- **File:** `summit-projects-1.3.4.plasmoid`
- **Original or Modification:** Modification
- **Licence:** GPLv3
- **Tags:** plasma6, widget, git, developer, glass
- **Store page:** https://store.kde.org/p/2383398
- **Logo:** projects-card.png
- **Pictures:** second-screen.jpg, projects-card.png

**Description:**

```text
The git projects you worked in last, on a Liquid Glass card: branch, uncommitted changes, commits not pushed yet, and your commits per day over the last week.

Click a project for a terminal there, or the editor button to open it in VS Code, Cursor, VSCodium, Zed, Kate or Sublime Text. Choose your folders, how many rows and which terminal and editor in its settings. Read-only and offline: git runs without taking locks, so a check never changes a repository.

Needs git. The glass is Liquid Glass by Jack Faith (jaxparrow07), used under GPL-3.0: https://github.com/jaxparrow07/liquidglass-kde-widgets. Glyphs: Octicons by GitHub Inc., MIT License. Inter Display is by Rasmus Andersson (SIL Open Font License). Part of Summit: https://github.com/VicegerentPrince/summit-desktop
```

---

## 5. Summit GitHub

- **Category:** Plasma 6 Applets
- **File:** `summit-github-1.3.4.plasmoid`
- **Original or Modification:** Modification
- **Licence:** GPLv3
- **Tags:** plasma6, widget, github, pull-requests, glass
- **Store page:** https://store.kde.org/p/2383399
- **Logo:** github-card.png
- **Pictures:** second-screen.jpg, github-card.png, links-settings.png

**Description:**

```text
Your GitHub day on a Liquid Glass card: builds of the repositories you pushed to last, your open pull requests with their checks, and the notifications that are about you.

It uses your gh login and keeps nothing else: no token to paste, and the last result stays readable offline. Choose the sections and how often it refreshes in its settings.

Links open in the Google Chrome profile that matches your GitHub email, so work and personal accounts stay apart. Pick another profile or your default browser on the Links page.

Needs the GitHub CLI (gh auth login). The glass is Liquid Glass by Jack Faith (jaxparrow07), used under GPL-3.0: https://github.com/jaxparrow07/liquidglass-kde-widgets. Glyphs: Octicons by GitHub Inc., MIT License. Inter Display is by Rasmus Andersson (SIL Open Font License). Part of Summit: https://github.com/VicegerentPrince/summit-desktop
```

---

## 6. Summit Wallpapers

- **Category:** Plasma 6 Applets
- **File:** `summit-wallpapers-1.3.4.plasmoid`
- **Original or Modification:** Original
- **Licence:** GPLv3
- **Tags:** plasma6, widget, wallpaper, wallhaven, panel
- **Store page:** https://store.kde.org/p/2383400
- **Logo:** wallpapers-gallery.jpg
- **Pictures:** wallpapers-gallery.jpg (the look Float), wallpapers-clear.jpg, wallpapers-stage.jpg, wallpapers-desktop-card.jpg
  (the card at 1.9 scale), summit-desktop.jpg. The first three show Discover over *Mountain*, a wallpaper from Plasma

**Description:**

```text
A wallpaper gallery for the panel or the desktop: your library plus endless top-rated Wallhaven pictures, 4K first, in 31 topics or by search.

Click the panel icon for a gallery of ~/Pictures/Wallpapers; click a picture to use it on the desktop and lock screen. Scroll on the icon to step through the library without opening anything, middle-click for a random one.

On the desktop it is a glass card that matches the other Summit cards: your pictures in a row, centred on the one in use. Scroll on it to step through them, click a picture beside the middle one to use it, or the middle one for the gallery. It follows the desktop, so a change from the panel, a terminal or System Settings moves it at once.

Discover tab: the most liked pictures on Wallhaven, in 31 topics (Mountains, Space, Cars, Anime, Games, Superheroes, Movies, Aurora and more) or by search, loading more as you scroll. 4K comes first, then smaller ones: down to 1440p on a 4K screen, down to your screen's own size on a smaller one. Safe for work only: Wallhaven is asked for nothing else, and pictures whose tags say otherwise are left out.

Optional: with a free Alpha Coders key of your own (Configure › Discover), Discover searches that site too once Wallhaven has shown everything. Alpha Coders gives apps family-friendly pictures only, and the widget checks their tags and descriptions as well.

Optional: let the accent colour follow each wallpaper (Configure › General). The colour is picked in a perceptual colour space, scored like Android's Material You and checked for WCAG AA contrast in your colour scheme; turning it off restores your scheme exactly.

Needs Python 3 with Pillow (Fedora: python3-pillow, Debian/Ubuntu: python3-pil, Arch: python-pillow). Pictures belong to the people who made them. The wall command inside the widget also works from a terminal. The desktop card's glass is Liquid Glass by Jack Faith (jaxparrow07), used under GPL-3.0: https://github.com/jaxparrow07/liquidglass-kde-widgets. Glyphs: Octicons by GitHub Inc., MIT License. Inter Display is by Rasmus Andersson (SIL Open Font License). Part of Summit: https://github.com/VicegerentPrince/summit-desktop
```

---

## 7. Summit (colour scheme)

- **Category:** Plasma Color Schemes
- **File:** `Summit.colors`
- **Original or Modification:** Original
- **Licence:** GPLv3
- **Tags:** colorscheme, dark, teal, graphite
- **Store page:** https://store.kde.org/p/2383401
- **Logo:** colours-settings.png
- **Pictures:** colours-settings.png, summit-desktop.jpg

**Description:**

```text
A cool, low-glare dark scheme: graphite surfaces (#171c23, #1d232c, #28313d), soft text (#dce3ea) and a teal accent (#4fd1c5), with dark text on highlights for strong contrast. Pairs with the Summit Glass Plasma style and the Liquid Glass widgets, and matches the Summit terminal and editor themes. Part of Summit: https://github.com/VicegerentPrince/summit-desktop
```

---

## 8. Summit Glass (Plasma style)

- **Category:** Plasma Themes
- **File:** `summit-glass-1.3.4.tar.gz`
- **Original or Modification:** leave blank
- **Licence:** LGPLv2
- **Tags:** plasma-style, glass, translucent, blur, panel
- **Store page:** https://store.kde.org/p/2383402
- **Logo:** summit-glass-cover.jpg
- **Pictures:** summit-glass-cover.jpg, glass-panel-before-after.png

**Description:**

```text
The stock Plasma style with a see-through, blurred panel.

Breeze, unchanged except for the panel: its fill is 42% opaque instead of 85%, so the blurred wallpaper shows through like frosted glass. It follows your colour scheme and accent colour. Everything else comes from the stock style at run time, so it keeps up with Breeze updates (the download is 5 KB).

Based on Breeze by the KDE Visual Design Group (LGPL). Part of Summit: https://github.com/VicegerentPrince/summit-desktop
```
