#!/usr/bin/env bash
#
# Flowblade v2.24.2 — launcher for the existing `myvenv`.
# Can be called from any directory; extra arguments are passed to Flowblade.

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
FLOWBLADE_TRUNK="$SCRIPT_DIR"
FLOWBLADE_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"

VENV="${FLOWBLADE_VENV:-/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/myvenv}"
PYTHON_EXECUTABLE="${PYTHON_EXECUTABLE:-$VENV/bin/python}"
SCRIPT_PATH="${FLOWBLADE_SCRIPT:-$FLOWBLADE_TRUNK/flowblade}"

# Keep Flowblade preferences, projects data and cache inside this project.
FLOWBLADE_PROFILE_DIR="${FLOWBLADE_PROFILE_DIR:-$FLOWBLADE_ROOT/.flowblade-profile}"
mkdir -p \
    "$FLOWBLADE_PROFILE_DIR/config" \
    "$FLOWBLADE_PROFILE_DIR/data" \
    "$FLOWBLADE_PROFILE_DIR/cache"

export FLOWBLADE_PROFILE_DIR
export XDG_CONFIG_HOME="$FLOWBLADE_PROFILE_DIR/config"
export XDG_DATA_HOME="$FLOWBLADE_PROFILE_DIR/data"
export XDG_CACHE_HOME="$FLOWBLADE_PROFILE_DIR/cache"

# Compact project-local session: one window and two editable tracks.
export FLOWBLADE_FORCE_SINGLE_WINDOW=1
export FLOWBLADE_TOTAL_TRACKS=2
export FLOWBLADE_AUTO_AUDIO_SPLIT=1
export FLOWBLADE_ALIGN_TRACKS_TOP=1
export FLOWBLADE_FREE_LAYOUT=0
export FLOWBLADE_SKIP_GPU_RENDER_TEST=1
export LIBGL_ALWAYS_SOFTWARE="${LIBGL_ALWAYS_SOFTWARE:-1}"
# JSON layout is written/read in the Flowblade project folder by default.
# Override FLOWBLADE_PROJECT_DIR to store it in another project directory.
FLOWBLADE_PROJECT_DIR="${FLOWBLADE_PROJECT_DIR:-$FLOWBLADE_ROOT}"
export FLOWBLADE_PROJECT_DIR
FLOWBLADE_LAYOUT_JSON="${FLOWBLADE_LAYOUT_JSON:-$FLOWBLADE_PROJECT_DIR/flowblade-layout.json}"
export FLOWBLADE_LAYOUT_JSON

# Prevent accidental second instances / second windows for this project-local session.
if command -v flock >/dev/null 2>&1; then
    exec 9>"$FLOWBLADE_PROFILE_DIR/flowblade.lock"
    if ! flock -n 9; then
        echo "Flowblade is already running; no second window opened."
        exit 0
    fi
fi

if [[ ! -x "$PYTHON_EXECUTABLE" ]]; then
    echo "Flowblade: Python executable not found or not executable: $PYTHON_EXECUTABLE" >&2
    echo "Set FLOWBLADE_VENV or PYTHON_EXECUTABLE, or create the virtual environment." >&2
    exit 1
fi

if [[ ! -f "$SCRIPT_PATH" ]]; then
    echo "Flowblade: launcher not found: $SCRIPT_PATH" >&2
    exit 1
fi

# Python-MLT from the distribution is installed locally in this venv.
# This directory is added automatically when present; a system-wide
# `python3-mlt` package works too because this venv uses system packages.
LOCAL_DEPS_DIR="$VENV/.flowblade-deps"
MLT_PYTHON_DIR="$LOCAL_DEPS_DIR/python3-mlt/usr/lib/python3/dist-packages"

if [[ -d "$MLT_PYTHON_DIR" ]]; then
    if [[ -n "${PYTHONPATH:-}" ]]; then
        export PYTHONPATH="$MLT_PYTHON_DIR:$PYTHONPATH"
    else
        export PYTHONPATH="$MLT_PYTHON_DIR"
    fi
fi

# Optional G'MIC tool, installed locally in this venv when available.
GMIC_DIR="$LOCAL_DEPS_DIR/gmic/usr"
GMIC_BIN_DIR="$GMIC_DIR/bin"
GMIC_LIB_DIR="$GMIC_DIR/lib/x86_64-linux-gnu"

if [[ -x "$GMIC_BIN_DIR/gmic" ]]; then
    export PATH="$GMIC_BIN_DIR:${PATH:-}"
fi

if [[ -d "$GMIC_LIB_DIR" ]]; then
    if [[ -n "${LD_LIBRARY_PATH:-}" ]]; then
        export LD_LIBRARY_PATH="$GMIC_LIB_DIR:$LD_LIBRARY_PATH"
    else
        export LD_LIBRARY_PATH="$GMIC_LIB_DIR"
    fi
fi

unset PYTHONHOME

# Recommended by Flowblade for SDL video-preview problems; callers can override.
export SDL12COMPAT_NO_QUIT_VIDEO="${SDL12COMPAT_NO_QUIT_VIDEO:-1}"
export GDK_BACKEND="${GDK_BACKEND:-x11}"
export SDL_VIDEODRIVER="${SDL_VIDEODRIVER:-x11}"

cd "$FLOWBLADE_TRUNK"

exec "$PYTHON_EXECUTABLE" "$SCRIPT_PATH" "$@"
