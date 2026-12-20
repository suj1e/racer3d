#!/usr/bin/env bash
# Launch RACER3D. Builds the Rust gdextension and imports the project on first run.
#   ./run.sh                        normal windowed game (1280x720)
#   ./run.sh -- --demo              headless-friendly autopilot demo start
#   ./run.sh --resolution 1920x1080
# Override tool paths with GODOT=/path/to/godot (defaults to the macOS app bundle).
set -euo pipefail
cd "$(dirname "$0")"
GODOT="${GODOT:-/Applications/Godot.app/Contents/MacOS/Godot}"

if [ ! -f rust/target/release/libracer3d_native.dylib ]; then
  echo "[run] building native extension (godot-rust gdext) ..."
  (cd rust && cargo build --release)
fi

if [ ! -d .godot ] || [ ! -f .godot/extension_list.cfg ]; then
  echo "[run] importing project assets ..."
  "$GODOT" --headless --path . --import >/dev/null 2>&1 || true
fi

exec "$GODOT" --path . --resolution 1280x720 "$@"
