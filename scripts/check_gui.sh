#!/usr/bin/env bash
# Test the interface off-screen. Run check.sh first. Needs mutter and the real PACK.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -n "${GUI_TEST:-}" ]] || : "${PACK:?set PACK to the Megapack folder}"
rm -f dist/gui_result
timeout 200 dbus-run-session -- mutter --headless --wayland --no-x11 --wayland-display=asset-importer-test \
    --virtual-monitor 1400x1000 -- \
    env DBUS_SESSION_BUS_ADDRESS="$DBUS_SESSION_BUS_ADDRESS" flatpak run --nosocket=x11 --nosocket=fallback-x11 --socket=wayland \
    --env=WAYLAND_DISPLAY=asset-importer-test --filesystem=xdg-run/asset-importer-test \
    --env=BLENDER_USER_RESOURCES="$PWD/dist/test-profile" --env=PACK="${PACK:-}" --env=IMAGES="${IMAGES:-}" \
    org.blender.Blender --window-geometry 0 0 1400 1000 --python "$PWD/tests/${GUI_TEST:-gui.py}" || true
[[ "$(cat dist/gui_result 2>/dev/null)" == OK ]]
