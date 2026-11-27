#!/usr/bin/env bash
set -euo pipefail

for ui_file in Designer/*.ui; do
    # Handle the case where no .ui files exist
    [[ -e "$ui_file" ]] || continue

    filename=${ui_file##*/}
    name=${filename%.ui}

    pyside6-uic "$ui_file" -o "Templates/${name}.py"
done
