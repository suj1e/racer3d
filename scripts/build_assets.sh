#!/usr/bin/env bash
# Rebuild all procedural assets (track definition -> Rust data, textures,
# car, circuit, trees, tree textures, beauty renders, synthesized audio).
# Requires Blender 5.3 (numpy inside) and a Python 3 with numpy for the tree
# texture generator (Blender's bundled Python works).
#   ./scripts/build_assets.sh              full rebuild + beauty renders
#   ./scripts/build_assets.sh --no-renders assets only (faster)
# Afterwards re-import in Godot and rebuild the Rust data table:
#   GODOT --headless --path . --import
#   (cd rust && cargo build --release)
set -euo pipefail
cd "$(dirname "$0")/.."
BLENDER="${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}"
GODOT="${GODOT:-/Applications/Godot.app/Contents/MacOS/Godot}"
PYTHON="${PYTHON:-python3}"

echo "== 1/8 export circuit centreline to Rust =="
python3 tools/gen_track_data.py

echo "== 2/8 procedural PBR textures + tyre text decals =="
"$BLENDER" -b --python blender/gen_textures.py

echo "== 3/8 hero car -> assets/models/car.glb + blender/car.blend =="
"$BLENDER" -b --python blender/build_car.py

echo "== 4/8 circuit + environment -> assets/models/track.glb + blender/track.blend =="
"$BLENDER" -b --python blender/build_track.py

echo "== 5/8 tree textures -> assets/textures/{bark*,leaf_atlas,foliage_core}.png =="
"$PYTHON" tools/gen_tree_textures.py

echo "== 6/8 tree prototypes -> assets/models/trees.glb + blender/trees.blend =="
"$BLENDER" -b --python blender/build_trees.py

echo "== 7/8 synthesized audio -> assets/audio/*.wav =="
"$PYTHON" tools/gen_audio.py

if [ "${1:-}" != "--no-renders" ]; then
  echo "== 8/8 EEVEE beauty renders -> renders/ =="
  "$BLENDER" -b --python blender/render_car.py
  "$BLENDER" -b --python blender/render_track.py
fi

echo
echo "Done. Now run:"
echo "  \"$GODOT\" --headless --path . --import"
echo "  (cd rust && cargo build --release)"
