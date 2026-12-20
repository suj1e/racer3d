#!/usr/bin/env bash
# Rebuild all Blender-authored assets (track definition -> Rust data, textures,
# car, circuit, beauty renders). Requires Blender 5.3 (python3 + numpy inside).
#   ./scripts/build_assets.sh              full rebuild + beauty renders
#   ./scripts/build_assets.sh --no-renders assets only (faster)
# Afterwards re-import in Godot and rebuild the Rust data table:
#   GODOT --headless --path . --import
#   (cd rust && cargo build --release)
set -euo pipefail
cd "$(dirname "$0")/.."
BLENDER="${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}"
GODOT="${GODOT:-/Applications/Godot.app/Contents/MacOS/Godot}"

echo "== 1/5 export circuit centreline to Rust =="
python3 tools/gen_track_data.py

echo "== 2/5 procedural PBR textures + tyre text decals =="
"$BLENDER" -b --python blender/gen_textures.py

echo "== 3/5 hero car -> assets/models/car.glb + blender/car.blend =="
"$BLENDER" -b --python blender/build_car.py

echo "== 4/5 circuit + environment -> assets/models/track.glb + blender/track.blend =="
"$BLENDER" -b --python blender/build_track.py

if [ "${1:-}" != "--no-renders" ]; then
  echo "== 5/5 EEVEE beauty renders -> renders/ =="
  "$BLENDER" -b --python blender/render_car.py
  "$BLENDER" -b --python blender/render_track.py
fi

echo
echo "Done. Now run:"
echo "  \"$GODOT\" --headless --path . --import"
echo "  (cd rust && cargo build --release)"
