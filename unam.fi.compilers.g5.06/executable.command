#!/usr/bin/env bash
# Opens the compiler GUI on macOS and Linux (double click, or run ./executable.command).
cd "$(dirname "$0")" || exit 1
bash setup/setup_and_run.sh
status=$?
if [ $status -ne 0 ]; then
    echo
    read -r -p "Press Enter to close..." _
fi
exit $status
