#!/usr/bin/env bash
# One-command verification (headless): rebuilds the Rust gdextension, re-imports,
# then runs the autopilot 3-lap race test and the manual-controls physics test.
#   ./scripts/verify.sh
# Logs are written to docs/test_race.log and docs/test_controls.log.
set -euo pipefail
cd "$(dirname "$0")/.."
GODOT="${GODOT:-/Applications/Godot.app/Contents/MacOS/Godot}"

echo "== build native extension =="
(cd rust && cargo build --release)

echo "== import project =="
"$GODOT" --headless --path . --import >/dev/null 2>&1 || true

echo "== test_controls: manual physics (throttle, steer, handbrake, brake, barrier) =="
"$GODOT" --headless --path . --script scripts/test_controls.gd > docs/test_controls.log 2>&1 || true
grep -E '^\[test_controls\]' docs/test_controls.log || true
grep -q 'RESULT ok=true' docs/test_controls.log

echo "== test_race: autopilot 3-lap race, lap timing, no wall hits =="
"$GODOT" --headless --path . --script scripts/test_race.gd > docs/test_race.log 2>&1 || true
grep -E '^(Godot Engine|Initialize godot-rust|\[test_race\]|\[racer3d-native\] (RaceNative ready|LAP|RACE))' docs/test_race.log || true
grep -q 'RESULT ok=true' docs/test_race.log

if [ "${1:-}" = "--with-gd" ]; then
  echo "== GDScript fallback (Web backend) parity tests =="
  "$GODOT" --headless --path . --script scripts/test_controls.gd -- --gd > docs/test_controls_gd.log 2>&1 || true
  grep -E '^\[test_controls\]' docs/test_controls_gd.log || true
  grep -q 'RESULT ok=true' docs/test_controls_gd.log
  "$GODOT" --headless --path . --script scripts/test_race.gd -- --gd > docs/test_race_gd.log 2>&1 || true
  grep -E '^\[test_race\] (RESULT|lap_times)' docs/test_race_gd.log || true
  grep -q 'RESULT ok=true' docs/test_race_gd.log
fi

echo "ALL CHECKS PASSED"
