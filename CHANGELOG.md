# Changelog

All notable changes to RACER3D (GT Sprint). Version rule: `0.1.x`; single source of truth: [`VERSION`](VERSION).

## [0.1.1] — 2026-12-21

Release: https://github.com/suj1e/racer3d/releases/tag/v0.1.1 (tag `v0.1.1`, commit `752ecb8`, desktop release run [50732975576](https://github.com/suj1e/racer3d/actions/runs/50732975576), Pages run [50732971136](https://github.com/suj1e/racer3d/actions/runs/50732971136)). Desktop assets (SHA-256 verified): `RACER3D-0.1.1-macos-universal.dmg` 108,030,045 B `cf16bb37…` · `RACER3D-0.1.1-windows-x64-setup.exe` 69,370,435 B `13cf4f9c…` · `RACER3D-0.1.1-linux-x86_64.AppImage` 70,228,472 B `23ce92be…`.

### Added

- **Detailed procedural forest** — `blender/build_trees.py` authors 8 tree/shrub prototypes into `assets/models/trees.glb` (tapered bent trunks, root flare/buttress roots, primary/secondary/tertiary branches, lumpy canopy cores, crossed leaf-sprig cards); `tools/gen_tree_textures.py` generates tiling bark albedo/normal/roughness, birch bark, foliage core and a 4×4 RGBA leaf-sprig atlas; `scripts/trees.gd` scatters 227 near trees/bushes + 190 distant forest trees as chunked MultiMeshes with per-instance yaw, non-uniform scale, height variation and tint.
- **Audio system** — `tools/gen_audio.py` synthesizes 13 WAV files (`assets/audio/`): engine loop, tyre scrub, off-track rumble, wind, stereo ambience, 24 s music loop, collision, UI click/confirm, countdown beep/GO, lap chime and finish fanfare. `scripts/audio.gd` builds Music/Engine/Tires/Ambience/SFX buses, drives loops from RPM/throttle/slip/speed/off-track telemetry, triggers one-shots from race signals, and persists master mute + 8-step volume (`user://racer3d_settings.cfg`). Clickable/tappable audio widgets live in menu, results and HUD; keyboard `M` / `-` / `=`.
- **Touch & mobile UI** — multi-touch steering pads, GAS/BRAKE/DRIFT pedals and AUTO/CAM/MENU buttons in `scripts/ui.gd` with mouse fallback; safe-area insets; responsive HUD/help/menu/results; dynamic `content_scale_size` orientation switch (1280×720 landscape ↔ 720×1280 portrait); `display/window/handheld/orientation=6`, HiDPI enabled.
- **Graphics quality tiers** — AUTO/HIGH/MEDIUM/LOW (`G`, menu GFX button, `--quality=` / `?quality=`) adjusting shadows, shadow atlas, MSAA, SSAO, glow, 3D resolution scale and forest density/shadows. AUTO = HIGH on desktop native, MEDIUM on desktop Web, LOW on mobile/touch Web.
- **Web PWA & autoplay unlock** — PWA manifest, icons and service worker; mobile texture compression (ETC2/ASTC); `html/head_include` AudioContext resume hook plus delayed loop start in `audio.gd` so Web audio unlocks on the first user gesture.
- **Tests/tooling** — `scripts/test_audio.gd`, `scripts/test_mobile.gd`, `tools/web_mobile_smoke.mjs`; `scripts/verify.sh` runs the new tests; desktop screenshots refreshed; verification evidence archived under `docs/checks_*`.
- **Godot AI editor plugin** — pre-existing working-tree installation of `addons/godot_ai` committed as-is with `project.godot` autoload/editor plugin configuration preserved.

### Changed

- `blender/build_track.py` no longer bakes low-poly blob trees into `track.glb`; re-exported track (247,220 verts / 222,470 polys, 38 materials). `blender/build_car.py` already used bundled DIN fonts; tree textures/audio generation added to `scripts/build_assets.sh`.
- `README.md` documents trees, audio, mobile/touch, graphics presets, PWA, controls and updated verification results.

### Preserved

- Rust physics/timing crate (`rust/src/lib.rs`, `track_data.rs`) untouched; native and GDScript fallback tests produce the baseline numbers (3 laps 84.075 s, best 27.808 s, 10,244 steps, 0 wall hits; controls 133.4 km/h, handbrake 3.33 vs 1.52 m/s, barrier 14.3 m/s → 73.2 → 90.4 km/h).

## [0.1.0] — 2026-12-20

- Initial public prototype: Godot 4.8 + Rust gdext GT sprint racer, 584.8 m RACER3D Raceway, 3-lap time attack, autopilot, GDScript Web fallback, macOS/Windows/Linux installers and GitHub Pages deployment at https://racer3d.fun.
