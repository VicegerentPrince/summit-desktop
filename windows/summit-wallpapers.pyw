"""Start Summit Wallpapers from this folder, with no console window: what the Start menu shortcut and "Start with
Windows" run while Summit runs from source (`pythonw summit-wallpapers.pyw`)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from summit_wallpapers.start import main  # noqa: E402

sys.exit(main())
