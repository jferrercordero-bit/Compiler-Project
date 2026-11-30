#!/usr/bin/env bash
# Prepares the environment and opens the compiler GUI on macOS and Linux.
set -u
cd "$(dirname "$0")/.." || exit 1
ROOT="$(pwd)"
echo "[INFO] Project detected at: $ROOT"
OS="$(uname -s)"
echo "[INFO] Operating system detected: $OS"

PY=""
for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
        PY="$candidate"; break
    fi
done
if [ -z "$PY" ]; then
    echo "[ERROR] Python 3.10 or later was not found."
    if [ "$OS" = "Darwin" ]; then echo "        Install it with: brew install python python-tk"
    else echo "        Install it with: sudo apt install python3 python3-tk python3-venv"; fi
    exit 1
fi
echo "[OK] Python detected: $($PY --version)"

if ! "$PY" -c "import tkinter" >/dev/null 2>&1; then
    echo "[ERROR] Tkinter is missing."
    if [ "$OS" = "Darwin" ]; then echo "        Install it with: brew install python-tk"
    else echo "        Install it with: sudo apt install python3-tk"; fi
    exit 1
fi
echo "[OK] Tkinter detected."

if command -v dot >/dev/null 2>&1; then
    echo "[OK] Graphviz detected: $(dot -V 2>&1)"
else
    echo "[WARN] Graphviz not found (optional, only for exporting the AST as PNG)."
fi

if [ -d .venv ]; then
    echo "[OK] Virtual environment .venv already exists."
elif "$PY" -m venv .venv >/dev/null 2>&1; then
    echo "[OK] Virtual environment .venv created."
else
    echo "[WARN] Could not create .venv (python3-venv missing). The system Python will be used."
fi
if [ -x .venv/bin/python ] && .venv/bin/python -c "import tkinter" >/dev/null 2>&1; then
    PY=".venv/bin/python"
fi

echo "[INFO] Installing Python dependencies..."
"$PY" -m pip install -q -r requirements.txt >/dev/null 2>&1 || true
echo "[INFO] Running environment checker..."
"$PY" tools/check_environment.py || exit 1
echo "[OK] Environment ready. Launching the compiler..."
exec "$PY" gui.py
