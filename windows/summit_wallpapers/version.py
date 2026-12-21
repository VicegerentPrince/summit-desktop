"""The app's version: the repository's VERSION file, or the copy a build puts next to this package."""
import os

REPO = "VicegerentPrince/summit-desktop"
HOMEPAGE = f"https://github.com/{REPO}"


def _read() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(here, "VERSION"), os.path.join(here, "..", "..", "VERSION")):
        try:
            with open(path, encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            pass
    return "0.0.0"


VERSION = _read()
# Wallhaven and GitHub see who is asking, and where to find the project
USER_AGENT = f"SummitWallpapers/{VERSION} (+{HOMEPAGE})"
