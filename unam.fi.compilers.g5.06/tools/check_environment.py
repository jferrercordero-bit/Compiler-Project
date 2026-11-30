"""Checks what the compiler needs before the GUI starts.

Mandatory: Python 3.10 or later and Tkinter (it comes with Python on Windows and macOS).
Optional:  Graphviz (the 'dot' command), only used to export the AST as a PNG image.
Exit code 0 when everything mandatory is present, 1 otherwise.
"""

import platform
import shutil
import subprocess
import sys


def check() -> int:
    missing = 0
    version = sys.version_info
    if version >= (3, 10):
        print(f"[OK]    Python {platform.python_version()}")
    else:
        print(f"[ERROR] Python {platform.python_version()} found, 3.10 or later is required")
        missing += 1

    try:
        import tkinter
        print(f"[OK]    Tkinter {tkinter.TkVersion}")
    except ImportError:
        missing += 1
        system = platform.system()
        hint = {"Linux": "sudo apt install python3-tk   (Fedora: sudo dnf install python3-tkinter)",
                "Darwin": "brew install python-tk"}.get(system, "reinstall Python and keep the 'tcl/tk' option checked")
        print(f"[ERROR] Tkinter is missing. Install it with: {hint}")

    if shutil.which("dot"):
        out = subprocess.run(["dot", "-V"], capture_output=True, text=True)
        print(f"[OK]    Graphviz: {(out.stderr or out.stdout).strip()}")
    else:
        print("[WARN]  Graphviz is not installed. The AST is still drawn in the GUI, but it cannot be exported as PNG.")

    print("[OK]    Environment ready." if not missing else "[ERROR] Fix the items above and run the program again.")
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(check())
