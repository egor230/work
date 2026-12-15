#!/bin/bash
# Launch the standalone PyQt6 two-track editor; does not replace GTK Flowblade
# when called directly, but root `flowblade.sh` routes here by default.
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="${1:-${FLOWBLADE_PROJECT_DIR:-$ROOT/.flowblade-pyqt6-project}}"
if [ "$#" -ge 1 ]; then shift; fi

if [ -n "${PYTHON_EXECUTABLE:-}" ]; then
    PYTHON_BIN="$PYTHON_EXECUTABLE"
elif [ -x '/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/myvenv/bin/python' ]; then
    PYTHON_BIN='/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/myvenv/bin/python'
else
    PYTHON_BIN="${PYTHON:-python3}"
fi

mkdir -p "$PROJECT_DIR"
exec "$PYTHON_BIN" "$ROOT/flowblade-trunk/Flowblade/FlowbladePyQt6.py" "$PROJECT_DIR" "$@"
