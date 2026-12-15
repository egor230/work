#!/usr/bin/env bash
# Flowblade v2.24.2 — launcher in the repository root.
# Can be called from any directory; extra arguments are passed to Flowblade.

set -euo pipefail

FLOWBLADE_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

exec "$FLOWBLADE_ROOT/flowblade-trunk/flowblade.sh" "$@"
