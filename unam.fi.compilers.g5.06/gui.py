"""Graphical interface of the final compiler: python gui.py"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

try:
    import tkinter  # noqa: F401
except ImportError:
    print("Tkinter is not installed. Run: python tools/check_environment.py")
    sys.exit(1)

from compiler.view.gui import launch  # noqa: E402

if __name__ == "__main__":
    launch()
