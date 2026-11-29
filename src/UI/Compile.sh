#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

command -v pyside6-uic >/dev/null || { echo "pyside6-uic not found; install PySide6" >&2; exit 1; }

for ui_file in Designer/*.ui; do
    # Handle the case where no .ui files exist
    [[ -e "$ui_file" ]] || continue

    filename=${ui_file##*/}
    name=${filename%.ui}

    pyside6-uic "$ui_file" -o "Templates/${name}.py"
done

python3 PatchTemplates.py
