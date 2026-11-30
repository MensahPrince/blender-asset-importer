#!/usr/bin/env bash
# Validate, build and smoke-test the extension without touching your Blender profile.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p dist
profile="$PWD/dist/test-profile"
rm -rf "$profile"
mkdir -p "$profile"

# Set BLENDER to use a different binary.
if [[ -n "${BLENDER:-}" ]]; then
    blender=(env BLENDER_USER_RESOURCES="$profile" PACK="${PACK:-}" "$BLENDER")
else
    blender=(flatpak run --env=BLENDER_USER_RESOURCES="$profile" --env=PACK="${PACK:-}" --filesystem="$PWD" org.blender.Blender)
fi

"${blender[@]}" --command extension validate "$PWD/asset_importer"
"${blender[@]}" --command extension build --source-dir "$PWD/asset_importer" --output-filepath "$PWD/dist/asset_importer.zip"
"${blender[@]}" --command extension install-file --repo user_default --enable "$PWD/dist/asset_importer.zip"
"${blender[@]}" --background --python-exit-code 1 --python "$PWD/tests/smoke.py"
