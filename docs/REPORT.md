# RACER3D — Engineering & Verification Report

Status: **complete prototype**, verified on macOS arm64 (windowed + headless). Prepared 2026-12-20.

## 1. Deliverables

| Area | Where | State |
| --- | --- | --- |
| Godot 4.8 project | `project.godot`, `scenes/main.tscn`, `scripts/main.gd`, `scripts/ui.gd` | Runs windowed (Metal) and headless; menu → countdown → 3-lap race → results → restart/menu |
| Rust gdext extension | `rust/` (`racer3d_native`), `racer3d_native.gdextension`, built `rust/target/release/libracer3d_native.dylib` | Compiled, loaded, drives all vehicle/timing/HUD logic |
| Blender sources | `blender/*.py`, `blender/car.blend`, `blender/track.blend` | Full procedural regeneration + saved .blend files |
| Godot assets | `assets/models/car.glb` (~8.0 MB), `assets/models/track.glb` (~30.0 MB), `assets/textures/`, `assets/fonts/` | Imported successfully (`--import`), used by the game |
| Beauty renders | `renders/*.png` (12 images, EEVEE) | Regenerated from the final models |
| Game screenshots | `screenshots/01…09_*.png` (1280×720) | From one automated windowed run |
| Tests & logs | `scripts/test_race.gd`, `scripts/test_controls.gd`, `docs/*.log` | All green |
| Docs | `README.md`, `docs/REPORT.md`, `LICENSE` (MIT), `.gitignore`, `run.sh`, `scripts/build_assets.sh`, `scripts/verify.sh` | — |

No sub-agents or persistent helper terminals were used; work was done directly in this workspace. The user's running Godot editor (pid 83870, `~/workspace/dev/godot-demo`), Blender and other apps were never touched; all Godot runs here were separate short-lived processes (headless or one windowed capture run) that exited on their own.

## 2. Environment & version compatibility

- macOS 27.2 arm64
- Godot `4.8.stable.official.6b1d9928d` (`/Applications/Godot.app/Contents/MacOS/Godot`)
- Blender `5.3.1` (`/Applications/Blender.app/Contents/MacOS/Blender`), numpy available in its Python
- rustc/cargo `1.99.1`, default toolchain `stable-aarch64-apple-darwin`
- godot-rust `godot = "0.5.6"` (newest on crates.io), features `["api-4-7"]`

**API compatibility decision.** gdext 0.5.6 tops out at `api-4-7`; no `api-4-8` feature exists. The library is therefore built against the 4.7 API and loaded by Godot 4.8; gdext reports `Initialize godot-rust (API v4.7.stable.official, runtime v4.8.stable.official, safeguards balanced)` and all tests pass. This is the only external compatibility compromise.

`Cargo.lock` is committed. The build uses whatever crates mirror the local cargo config provides (here `rsproxy`); `godot 0.5.6` et al. are pinned in the lockfile.

## 3. Architecture

```
Godot 4.8 (main.gd)                                Rust gdext (RaceNative : Node)
───────────────────                                ────────────────────────────────
loads track.glb / car.glb, builds env/sun/sky      physics_process @120 Hz fixed step:
state machine: menu | countdown | racing | done     inputs (locked / autopilot / manual)
keyboard input → native.set_controls(...)           engine, gearbox, tires, drag, brakes
mirrors native pose/speed/rpm to car visuals        localisation on 585-pt centreline
cameras (chase / hood / orbit)                      barrier collisions + wall_hit signal
HUD + menu + results drawn by ui.gd  ◀── getters ── start/finish crossing, laps, timing
        signals: race_started, lap_completed,      autopilot (pure pursuit, curvature braking)
        race_finished, wall_hit, off_track_changed
```

- `scripts/main.gd` builds the whole 3D scene at runtime (track instance, car instance, `RaceNative` node named `RaceNative`, `WorldEnvironment`, `DirectionalLight3D`, `Camera3D`, `CanvasLayer` UI).
- `scripts/ui.gd` is a single custom `_draw()` control (no default theme, no engine fonts).
- Rust reads the generated `track_data.rs`; `tools/gen_track_data.py` derives it from `blender/track_def.py`, so Blender and Rust share one circuit definition (length 584.79 m, half width 6.5 m, barrier offset 8.35 m, grid 9 m before the line, lateral −2.5 m).

## 4. What was built (asset detail)

### Hero car — `assets/models/car.glb`
- 8,026,948 bytes, **27 materials**, **7 embedded textures**; `blender/car.blend` 2.7 MB.
- Body ≈ 43k verts / 41k polys (lofted, subdivided, wheel-arch detours); wheels ≈ 10.7k verts / 10k polys each.
- Features: carbon splitter + canards, intakes and brake ducts, grille mesh, smoked headlight clusters with emissive DRL, side skirts, carbon mirrors, door roundel + `07` + RACER3D wordmark, windscreen banner, full-width tail-light bar, carbon wing with endplates/pylons, roof louvres, shark fin, rear mesh, diffuser fins, twin exhausts, rain light, interior tub/dash/steering wheel/racing seats/roll cage, detailed wheels with tread + sidewall text (`RACER3D SPORT`, `265/35 R19 TREADWEAR 280`), rims with spokes/hub/lug nuts, brake discs and red calipers.
- Materials: clearcoat metallic yellow + gloss black paint, carbon fibre, smoked glass, rubber, steel/chrome/matte wheel finishes, emissive lamps, fabrics.

### Circuit — `assets/models/track.glb`
- 30,035,644 bytes, **42 materials**, **12 embedded textures**, **260,734 verts / 246,880 polys**; `blender/track.blend` 7.6 MB.
- 584.79 m, 8 corners, 6.5 m half width; crowned road with edge lines, procedural asphalt, cracks/patches, rubber racing line, braking skid decals, chequered start/finish strip, grid box; kerbs on main corners; tyre walls on corner exits; Armco on both sides; start/finish gantry with five light pods; pit lane entry/exit, pit wall with sponsor boards, pit building with canopy/garages/glazing, timing tower; grandstand with roof, seats, spectators, catch fence; floodlights; ~65 trees; hills; ground plane.

### Textures — `blender/gen_textures.py` → `assets/textures/`
numpy-seamless procedural maps: asphalt (albedo/normal/rough), grass (albedo/normal), carbon (albedo/normal/rough), tyre tread (albedo/normal/rough), tyre sidewall (albedo/normal), kerb (albedo/normal), chequer, concrete (albedo/normal/rough), rubber decal RGBA. Text decals are rendered with Blender EEVEE (`text_render.py`).

### Renders (EEVEE, final models)
`renders/`: `car_hero_front`, `car_hero_rear`, `car_side`, `car_front`, `car_detail_wheel`, `car_detail_front`, `track_aerial_start`, `track_overview`, `track_trackside_start`, `track_turn1`, `track_chicane`, `track_pitlane` (12 PNGs, ~22 MB total). Lighting: 3-point studio area lights for the car; custom gradient sky + sun for the track; AgX view transform, EEVEE ray-tracing enabled.

## 5. Rust extension — behaviours and why it is "real"

Everything below is computed in Rust and only displayed by GDScript:
- 120 Hz fixed physics: engine torque curve, 8-speed auto with hysteresis, rpm/limiter/idle creep, aero drag, rolling resistance, downforce-scaled lateral grip, friction circle, understeer/oversteer, lateral slip relaxation, handbrake rear-grip drop, off-track/kerb grip, reverse-at-rest, speed-sensitive steering.
- nearest-centreline localisation (s, signed lateral, on-track, off-track events).
- barrier envelope at ±8.35 m: only impacts with inward speed > 1 m/s scrub speed and emit `wall_hit` (cooldown 0.6 s); light/continuous contact just cancels inward velocity and realigns yaw to the wall so scraping does not stop the car.
- start/finish crossing → `race_started`, lap counting, `lap_completed(lap, time, best)`, `race_finished(total, best)`.
- controls lock takes precedence over autopilot (fixes the countdown: the car is held at 0 km/h and timing starts only after GO and crossing the line).
- autopilot for attract mode / `--demo` / tests.
- `godot_print!` readiness line, lap lines, finish line and 1 Hz telemetry lines.

## 6. Verification results

### 6.1 `scripts/test_race.gd` (headless, `docs/test_race.log`)
```
Initialize godot-rust (API v4.7.stable.official, runtime v4.8.stable.official, safeguards balanced)
[racer3d-native] RaceNative ready | gdext 0.5.6 (API 4.7) on Godot 4.8-stable (official) | circuit 584.79 m, 585 centreline points, 120 native physics ticks/s
[test_race] signal lap_completed lap=1 time=28.458 best=28.458
[test_race] signal lap_completed lap=2 time=27.808 best=27.808
[test_race] signal lap_completed lap=3 time=27.808 best=27.808
[racer3d-native] RACE FINISHED: 3 laps in 84.075s, best lap 27.808s, wall hits 0
[test_race] signal race_finished total=84.075 best=27.808
[test_race] RESULT ok=true finished=true laps=3 wall_hits=0 offroad_events=0 physics_steps=10244 total=84.075 best=27.808
[test_race] lap_times=[28.458, 27.808, 27.808] helper=racer3d_native 0.1.0 | gdext godot 0.5.6 | godot 4.8-stable (official)
EXIT=0
```

### 6.2 `scripts/test_controls.gd` (headless, `docs/test_controls.log`)
```
[test_controls] A locked: speed=0.00 km/h grid_s=575.79 lap=0
[test_controls] A 4.0s full throttle: speed=133.4 km/h s=73.2 m lap=1 started=true race_time=2.717
[test_controls] B steering @122 km/h: heading 0.000 -> right 0.107 -> left -0.029 rad, lateral=-0.08 m
[test_controls] C handbrake @95 km/h: normal max slip=1.52 m/s, handbrake max slip=3.33 m/s, speed after=92.4 km/h, wall_hits=0
[test_controls] D brake: 122.3 km/h -> 1.61 km/h in 3.5 s
[test_controls] E barrier: pre=109.8 km/h impact=14.3 m/s speed_after=73.2 km/h lat=+7.35 hits=1 | easing off 1.8s: speed=90.4 km/h hits=1
[test_controls] RESULT ok=true off_events=1 steps=741
```

### 6.3 Windowed run + screenshots (`docs/screenshots_run.log`)
- Command: `Godot --path . --resolution 1280x720 -- --shots=<project>/screenshots`
- Output: `[shots] DONE (9 screenshots) total=84.075 best=27.808 wall_hits=0`, `EXIT=0`.
- Start sequence in the log is now correct: `[main] GO` → save `02_race_go.png` (0 km/h, gear N, lap 0/3, GO on screen, car on grid) → `START/FINISH crossed at speed 50.6 km/h -> lap 1/3 timing started` → later shots.
- Shot list: 01 menu, 02 GO/grid, 03 straight 120 km/h, 04 turn 1 (lap 2/3, best 0:28.458), 05 back straight, 06 hood camera, 07 chicane, 08 final lap (best/last 0:27.808), 09 results (1:24.075, best 0:27.808, lap rows, actions).
- Every saved image is 1280×720; all nine were visually reviewed. Issues found on earlier iterations and fixed: speed digits not right-aligned (jitter/overlap with KM/H), results banner overlapping the lap table, GO flash lingering, chase camera too far/high, hood camera showing windshield edge, countdown autopilot roll before GO, lap block showing timing before first crossing.

### 6.4 Headless main-scene smoke (`docs/demo_headless.log`)
`Godot --headless --path . --quit-after 1400 -- --demo` → `start_race` → `[main] GO` → `START/FINISH crossed … lap 1/3 timing started` → `[main] signal race_started`; no script errors or warnings.

## 7. Problems found and resolved during verification

1. **`ExtensionLibrary` type name** — earlier compile error; resolved with the correct `#[gdextension]` entry-point setup (gdext 0.5.6, `api-4-7`); library builds cleanly and initialises at runtime.
2. **Countdown autopilot bug** — autopilot was evaluated before the controls lock, so in the game the car drove 9 m across the line before GO and lap timing started during the countdown. In Rust the lock now takes precedence; `02_race_go.png` is captured on a pending-GO flag (first racing frame) and `test_race.gd` now awaits `process_frame` so its `reset_race()` happens after `_ready()` locked the grid.
3. **Barrier scraping killed speed** — light continuous contact was treated like an impact. Now only inward impacts > 1 m/s emit `wall_hit`/scrub speed; continuous contact cancels inward velocity and realigns yaw. Verified by test E (109.8 → 73.2 km/h on impact, recovers to 90.4 km/h easing off, exactly 1 hit).
4. **Handbrake ineffective** — retuned rear lateral grip so slip rises from 1.52 to 3.33 m/s at ~95 km/h.
5. **HUD/UI layout** — right-aligned speed digits, resized results sheet, camera refinements, removed an overlapping result banner, shortened GO flash.
6. **Hood camera** moved ahead/above the bonnet so the windscreen/cowl no longer intrudes.
7. **GLB textures extracted by Godot importer** (`assets/models/*.png`) are treated as generated artifacts and git-ignored.

## 8. Reproducing

```bash
./scripts/verify.sh        # rebuild rust, re-import, run both headless tests, grep RESULT ok=true
./run.sh                   # play (builds dylib / imports on first run)
./scripts/build_assets.sh  # regenerate textures, GLBs, .blend files and renders via Blender 5.3
```
Raw command list and details are in `README.md`.

## 9. Residual risks / limitations

- Single-car time attack: no opponents, no collision between cars, no audio.
- Flat 2D vehicle model at 120 Hz (no suspension/roll/pitch/jumps); visuals tilt/roll is cosmetic only.
- gdext 4.7 API used on Godot 4.8 runtime (verified working, not a native 4.8 binding).
- Tested only on macOS arm64; Windows/Linux library paths in `.gdextension` are untested.
- Non-macOS rebuilds of assets would need adjusted font paths in `text_render.py` (UI fonts and textures are bundled, so only *regeneration* is affected).
- Bundled DIN/Andale fonts come from macOS; replace before any redistribution.
- `docs/screenshots_run.log` and `docs/test_race.log` are from real timed runs (84 s of simulated 3-lap racing each); timing can vary by a millisecond or two with frame pacing but physics is fixed-step.
