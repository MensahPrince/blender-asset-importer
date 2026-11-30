#!/usr/bin/env bash
# Test image brushes by sculpting off-screen. Run check.sh first.
set -euo pipefail
cd "$(dirname "$0")/.."
scripts/make_images.sh "$PWD/dist/images"
export IMAGES="$PWD/dist/images" GUI_TEST=images.py PACK="${PACK:-}"
exec scripts/check_gui.sh
