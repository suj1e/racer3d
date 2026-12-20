# RACER3D — GT Sprint

A small, complete 3D racing-game prototype built end-to-end with three tools:

- **Blender 5.3** procedurally authors the hero car and the full circuit environment (PBR materials, procedural textures, .blend sources).
- **Godot 4.8** (Forward+, Metal on macOS) runs the game: scene assembly, sky/sun lighting, cameras, start lights, HUD, timing board and results sheet.
- **Rust + godot-rust/gdext 0.5.6** (`racer3d_native`, compiled `cdylib` loaded through `racer3d_native.gdextension`) owns the real vehicle physics, circuit localisation, barrier collisions, lap/timing logic, HUD telemetry and an autopilot.

You drive a yellow GT3-style car for **3 laps** of the **584.8 m, 8-turn RACER3D Raceway**, with a grandstand, pit lane, timing tower, tyre walls, kerbs, floodlights and hills.

**▶ Play in the browser: https://racer3d.fun** (GitHub Pages, custom domain, HTTPS enforced). `http://` and `www.` redirect to it, and https://suj1e.github.io/racer3d/ redirects to the custom domain. The Web build runs entirely in WebGL2 and uses a GDScript port of the native simulation — see [Web version](#web-version-github-pages).

![RACER3D hero render](renders/car_hero_front.png)

---

## Quick start (macOS, Apple silicon)

Requirements for *running*: Godot **4.8** at `/Applications/Godot.app`, Rust toolchain (only if you rebuild the extension — a compiled `libracer3d_native.dylib` is produced by the first-run script, it is not committed).

```bash
cd racer3d

# one-shot: builds the Rust dylib if missing, imports assets if needed, launches 1280x720 window
./run.sh
```

Manual equivalent:

```bash
cd rust && cargo build --release && cd ..                                         # ~2 min first time
/Applications/Godot.app/Contents/MacOS/Godot --headless --path . --import         # first-time asset import
/Applications/Godot.app/Contents/MacOS/Godot --path . --resolution 1280x720
```

> The `macos.debug`/`macos.release` entries of `racer3d_native.gdextension` both point at `rust/target/release/libracer3d_native.dylib`. The committed `.gdextension` also lists Windows/Linux paths (`cargo build --release` on those hosts) but only macOS has been built and verified here.

### Web version (GitHub Pages)

- **URL:** **https://racer3d.fun** (live; Pages custom domain `racer3d.fun`, HTTPS enforced). `http://racer3d.fun` and `https://www.racer3d.fun` 301 → `https://racer3d.fun`; https://suj1e.github.io/racer3d/ 301 → `racer3d.fun`. TLS: Let's Encrypt certificate `CN=racer3d.fun` (SAN `racer3d.fun`, `www.racer3d.fun`), valid 2026-12-20 → 2027-03-20, auto-renewed by GitHub Pages.
- **Deployment:** `.github/workflows/pages.yml` runs on every push to `main` (and on manual dispatch): installs Godot 4.8 + Web export templates on the runner (templates cached), runs `--import`, exports the **Web** preset (`export_presets.cfg`, single-threaded, `gl_compatibility` renderer override for web), copies `CNAME` (`racer3d.fun`) into the artifact and deploys with `actions/deploy-pages`. The Pages site is configured as **Source: GitHub Actions** (`build_type=workflow`); the workflow needs no Rust build (first deploy: run 50628040880, 58 s, success). Final DNS/TLS/Pages evidence is archived in `docs/dns_status.txt`.
- **Browser runtime:** `RaceNative` (gdext dylib) cannot load in a browser. godot-rust 0.5.6 only offers an experimental `experimental-wasm-nothreads` feature and would need an Emscripten toolchain, so the Web build uses **`scripts/race_native_gd.gd`** — a line-for-line GDScript port of `rust/src/lib.rs` (same engine/brake/grip model, barrier collision, lap timing, autopilot, signals and getters, sharing the generated `scripts/track_data.gd`). `scripts/main.gd` picks Rust whenever `ClassDB.class_exists("RaceNative")` is true (desktop), otherwise the GDScript node. **Desktop still runs the Rust dylib.**
- **Parity:** `test_controls.gd -- --gd` and `test_race.gd -- --gd` produce identical numbers to the Rust runs (133.4 km/h, handbrake 3.33 vs 1.52 m/s, wall 14.3 m/s → 73.2 → 90.4 km/h; race 84.075 s, best 27.808 s, steps 10,244). In-browser telemetry runs in real time (1 s of sim per 1 s wall clock).
- **Live verification:** headless Chrome played the deployed https://racer3d.fun end-to-end: menu → click START RACE → countdown → hold `W` 4 s (137.7 km/h manual) → `P` autopilot → `C` hood camera → 3 laps in 83.750 s (best 27.808 s, 0 wall hits) → results → `R` restart, with **0 JS errors / 0 failed requests**. Artifacts: `docs/web_checks_live/` (7 screenshots, `web_console.log`, `web_summary.json`). Same test against a local export: `docs/web_checks/`.
- **Cost:** first load fetches `index.wasm` (~32 MB) + `index.pck` (~37 MB); no SharedArrayBuffer / COOP-COEP headers required (single-threaded).
- **Local Web export + browser test:**

  ```bash
  /Applications/Godot.app/Contents/MacOS/Godot --headless --path . --export-release Web web/index.html
  (cd web && python3 -m http.server 8123 --bind 127.0.0.1 &)
  node tools/web_smoke.mjs http://127.0.0.1:8123/ docs/web_checks
  ```

  `tools/web_smoke.mjs` drives headless Chrome over CDP: load → screenshot menu → click START RACE → countdown → hold `W` (manual driving, verifies speed > 60 km/h) → `P` autopilot → `C` hood camera → 3 laps → results → `R` restart, collecting console errors. Results: `docs/web_checks/web_summary.json` (`ok: true`, `errors: 0`), transcript `docs/web_checks/web_console.log`, 7 screenshots.

- **Custom domain DNS (configured and live):** `racer3d.fun` is registered at Alibaba Cloud / HiChina (`dns15.hichina.com`, `dns16.hichina.com`). The records below are now in place and resolve from 8.8.8.8, 1.1.1.1 and Cloudflare DoH; `https://racer3d.fun` returns HTTP 200 with a valid Let's Encrypt certificate. For reference, the required records are:

  | Type | Host | Value |
  | --- | --- | --- |
  | A | `@` | `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153` |
  | AAAA | `@` | `2606:50c0:8000::153`, `2606:50c0:8001::153`, `2606:50c0:8002::153`, `2606:50c0:8003::153` |
  | CNAME (optional) | `www` | `suj1e.github.io` |

  Note the AAAA targets use four different /64 prefixes (`8000`, `8001`, `8002`, `8003`), not sequential host suffixes in `8000::`. After DNS was live, re-saving the custom domain via the Pages API (`cname` cleared then set again) triggered GitHub's Let's Encrypt authorization; the certificate was approved within ~1 minute and "Enforce HTTPS" (`https_enforced=true`) was enabled. `CNAME` in the repo root and the Pages custom-domain field are set to `racer3d.fun`.

### Controls

| Action | Keys |
| --- | --- |
| Throttle / brake (reverse at standstill) | `W` / `S` or `↑` / `↓` |
| Steer | `A` / `D` or `←` / `→` |
| Handbrake / drift | `Space` |
| Camera: chase ↔ hood | `C` |
| Toggle autopilot (attract / demo) | `P` |
| Restart race | `R` |
| Menu / results navigation | `↑` `↓` / `W` `S`, `Enter` / `Space` |
| Back / pause to menu | `Esc` |

Menu: **01 START RACE**, **02 HOW TO PLAY**, **03 QUIT**. On the results sheet: **01 RACE AGAIN**, **02 BACK TO MENU**, **03 QUIT** (also `R`, `Esc`, `Q`).

### Gameplay / rules

1. Start Race → 3.35 s countdown with the gantry's red start lights, then **GO** (lights out). Controls are locked on the grid by the Rust extension (`controls_locked`) until GO.
2. The car is placed 9 m before the start line; race/lap timing starts on the first crossing of the line (grid → race is not timed).
3. 3 laps. A lap completes at each start/finish crossing, producing `lap_completed(lap, time, best)`; the third crossing fires `race_finished(total, best)` and the results screen.
4. Kerbs give slightly less grip; grass is slow and low-grip; Armco / tyre walls reflect the car, scrub speed proportional to impact and realign its yaw. Only genuine impacts emit `wall_hit` (throttled); leaning on a barrier does not stop the car.
5. Handbrake lowers rear lateral grip so the car slides (drift), at the cost of speed.
6. The results screen shows total time, best lap, all lap times (best highlighted), laps and barrier contact count.

The autopilot (`P`) is a pure-pursuit steering + curvature-based braking driver computed inside the Rust extension; it runs the same physics as the player (used for the menu attract camera, the `--demo` flag and the headless race test — around 27.8 s per lap).

---

## Screenshots (actual game, 1280×720, Godot 4.8 Metal)

The 9 shots are produced automatically by one windowed run:

```bash
/Applications/Godot.app/Contents/MacOS/Godot --path . --resolution 1280x720 -- --shots=/ABS/PATH/screenshots
```

| | |
| --- | --- |
| ![](screenshots/01_menu.png) **01 Menu** | ![](screenshots/02_race_go.png) **02 Grid, lights out, GO** |
| ![](screenshots/03_race_straight.png) **03 Start/finish straight (120 km/h)** | ![](screenshots/04_race_turn1.png) **04 Turn 1, lap 2/3 with best lap** |
| ![](screenshots/05_race_backstraight.png) **05 Back straight** | ![](screenshots/06_race_hoodcam.png) **06 Hood camera** |
| ![](screenshots/07_race_chicane.png) **07 Chicane** | ![](screenshots/08_final_lap.png) **08 Final lap, best 0:27.808** |
| ![](screenshots/09_results.png) **09 Results sheet** | |

UI design notes: one shared language across menu, HUD, countdown and results — carbon ink `#0c0d0e`, paper `#f0ece2`, racing yellow `#f2b100`, signal red `#e2392a`, grey `#9c988f`; local **DIN Condensed Bold / DIN Alternate Bold / Andale Mono** (bundled in `assets/fonts/`); no gradients, no glow, no cards-in-cards, no emoji. HUD = timing block (lap, current, best, last) top-left, circuit map with live progress top-right, instrument cluster (RPM strip with gear tick marks, gear, right-aligned speed, throttle/brake traces, off-track warning) bottom-right.

## Blender renders (EEVEE, sources in `blender/`)

| Car | Track |
| --- | --- |
| ![](renders/car_hero_front.png) | ![](renders/track_aerial_start.png) |
| ![](renders/car_hero_rear.png) | ![](renders/track_overview.png) |
| ![](renders/car_side.png) | ![](renders/track_turn1.png) |
| ![](renders/car_detail_wheel.png) | ![](renders/track_chicane.png) |
| ![](renders/car_detail_front.png) | ![](renders/track_pitlane.png) |
| ![](renders/car_front.png) | ![](renders/track_trackside_start.png) |

---

## What is in the box

```
racer3d/
├── project.godot               Godot 4.8 project (Forward+, 1280x720, 120 Hz physics)
├── racer3d_native.gdextension  GDExtension manifest -> rust/target/release/libracer3d_native.dylib
├── run.sh                      launcher: builds the dylib / imports on first run, then starts the game
├── scenes/main.tscn            single scene, everything else built in scripts/main.gd
├── scripts/
│   ├── main.gd                 state machine (menu/countdown/racing/finished), asset loading,
│   │                           environment/sun/sky, cameras, car visuals, input, shots mode
│   ├── ui.gd                   fully custom-drawn UI (menu, how-to-play, HUD, minimap,
│   │                           countdown lights, GO, results)
│   ├── test_race.gd            headless 3-lap autopilot race test
│   ├── test_controls.gd        headless manual physics test (throttle/steer/handbrake/brake/wall)
│   ├── race_native_gd.gd       GDScript port of the Rust RaceNative (used by the Web build)
│   ├── track_data.gd           generated centreline for the GDScript fallback (same source)
│   ├── build_assets.sh         regenerate textures, GLBs, .blend and renders with Blender
│   └── verify.sh               rebuild Rust + import + run both headless tests (--with-gd adds fallback parity tests)
├── export_presets.cfg          Godot export presets (Web: single-threaded, GL Compatibility, gdext excluded)
├── CNAME                       racer3d.fun (custom domain for GitHub Pages)
├── .github/workflows/pages.yml CI: Godot 4.8 Web export -> GitHub Pages (Actions)
├── rust/                       gdext crate `racer3d_native` (Cargo.toml, Cargo.lock, src/)
│   ├── src/lib.rs              RaceNative class: physics, collisions, timing, autopilot, signals
│   └── src/track_data.rs       generated centreline (585 points) from blender/track_def.py
├── blender/
│   ├── track_def.py            single source of truth for circuit geometry
│   ├── gen_textures.py         procedural seamless PBR textures -> assets/textures/
│   ├── text_render.py          Crisp text decals (tyre sidewalls) via Blender/EEVEE
│   ├── build_car.py            procedural GT3 car -> car.blend + assets/models/car.glb
│   ├── build_track.py          procedural circuit + pit/grandstand/gantry/barriers/trees/... -> track.blend + assets/models/track.glb
│   ├── render_car.py / render_track.py   EEVEE beauty renders -> renders/
│   └── car.blend, track.blend  saved Blender 5.3.1 sources (materials, cameras, lights)
├── assets/
│   ├── models/car.glb, track.glb
│   ├── textures/               generated PBR maps (albedo/normal/roughness), decals
│   └── fonts/                  DINCondensedBold.ttf, DINAlternateBold.ttf, AndaleMono.ttf
├── tools/gen_track_data.py     track_def.py -> rust/src/track_data.rs + scripts/track_data.gd
├── tools/web_smoke.mjs         headless-Chrome CDP end-to-end test of the exported Web build
├── renders/                    EEVEE beauty renders (car, track)
├── screenshots/                actual gameplay screenshots (9)
├── docs/                       REPORT.md + captured verification logs + web_checks/ (browser run)
└── LICENSE (MIT)
```

### The hero car (`assets/models/car.glb`, ~8.0 MB, 27 materials, 7 embedded textures)

Procedural GT3-style race car built in `blender/build_car.py` (saved as `blender/car.blend`):

- lofted, subdivided body (front wing/fender volumes, nose, cabin, shoulders, ducktail) with real wheel-arch cut-outs; ~43k vertices / 41k polys for the body alone,
- carbon front splitter with canards, intakes/brake ducts, grille mesh, smoked headlight clusters with DRL emitters, side skirts, carbon mirrors,
- doors with roundel / `07` number and RACER3D wordmark, windscreen banner, rear plate,
- carbon rear wing (main plane, flap, endplates, swan pylons), roof louvres, shark fin, full-width tail-light bar, rear mesh, diffuser fins, twin exhaust tips, rain light,
- interior: tub, dashboard, steering wheel, two striped racing seats, roll cage,
- four detailed wheels (~10.7k verts each): rounded tyre profile with textured tread + sidewall lettering (`RACER3D SPORT`, `265/35 R19 TREADWEAR 280`), rim lip/barrel, five twin spokes, hub, centre cap, lug nuts, brake disc and red caliper,
- materials: metallic clearcoat yellow (`#f2b100`-family) and gloss black paint, woven carbon fibre, smoked glass, rubber, Matte/steel/chrome wheel finishes, emissive lamps, interior fabrics.

### The circuit (`assets/models/track.glb`, ~30 MB, 42 materials, 12 embedded textures; 260,734 verts / 246,880 polys)

Built in `blender/build_track.py` from `blender/track_def.py` (closed centreline 584.79 m, half width 6.5 m, barrier offset 8.35 m, 8 corners; saved as `blender/track.blend`):

- crowned asphalt ribbon with white edge lines, procedural asphalt albedo/normal/roughness, cracks and patch seams, a rubbered-in racing line and braking skid decals, chequered start/finish strip and grid boxes,
- red/white kerbs on the main corners, grass run-off, ~65 trees, distant hills, large ground plane,
- Armco barriers with posts on both sides, outside tyre walls (stacked textured tyres) at the major corners,
- start/finish gantry: truss, signage, five start-light pods (lit red during countdown from GDScript),
- pit lane entry/exit, concrete pit wall with sponsor boards, pit building with canopy, garage doors, glazing and timing tower with LED board, grandstand with stepped terrace, seats, spectators, roof, columns and catch fence,
- floodlight poles with lamp heads, sun + custom gradient sky in Godot.

### Procedural textures (`blender/gen_textures.py` → `assets/textures/`)

Tileable/decals: `asphalt_{albedo,normal,rough}`, `grass_{albedo,normal}`, `carbon_{albedo,normal,rough}`, `tire_tread_{albedo,normal,rough}`, `tire_sidewall_{albedo,normal}`, `curb_{albedo,normal}`, `checker_albedo`, `concrete_{albedo,normal,rough}`, `rubber_decal` (RGBA). Text decals are rendered through Blender (EEVEE) with bundled DIN fonts.

---

## Rust native extension (`racer3d_native`)

`rust/Cargo.toml`: `crate-type = ["cdylib"]`, `godot = { version = "0.5.6", features = ["api-4-7"] }`, release profile `opt-level=3`, thin LTO, symbols stripped. `Cargo.lock` is committed.

**Version note (verified):** gdext 0.5.6 is the newest godot-rust release; its highest Godot API feature is `api-4-7` (there is no `api-4-8` yet). The dylib therefore initialises as `API v4.7.stable.official` inside the **Godot 4.8** runtime (`runtime v4.8.stable.official`), which works and is printed in the log on every run.

`RaceNative` extends `Node` and runs its own **120 Hz** fixed-step integration in `physics_process`. GDScript only feeds inputs and mirrors state for visuals/UI.

Physics / logic in Rust (`rust/src/lib.rs`):

- engine torque curve, 8-speed auto gearbox with shift hysteresis, RPM/rev limiter, idle creep, drag (air + rolling), downforce-sensitive lateral grip, friction circle, understeer/oversteer balance, lateral slip relaxation, handbrake (rear grip drop), off-track/kerb grip modifiers, reverse-at-standstill behavior, speed-sensitive steering;
- localisation of the car on the 585-point centreline (`s`, signed lateral offset, tangent), on-track/off-track state;
- barrier collisions against the ±8.35 m envelope: reflection with restitution, speed scrub proportional to inward impact speed, yaw realignment to the wall, one-shot throttled `wall_hit` reporting;
- start-line crossing detection, lap counting, lap/best/total timing, finish detection, grid placement;
- HUD telemetry (speed, rpm, gear, slip, applied throttle/brake, progress, lateral offset);
- autopilot (pure pursuit + curvature braking) used for attract mode, `--demo` and tests;
- signals: `race_started`, `lap_completed(lap, time, best)`, `race_finished(total, best)`, `wall_hit(speed_loss_kmh)`, `off_track_changed(off_track)`.

Main `#[func]` API: `reset_race(laps)`, `set_controls_locked(bool)`, `is_controls_locked()`, `set_controls(throttle, brake, steer, handbrake)`, `set_autopilot(bool)`, `is_autopilot()`, `set_telemetry_logging(bool)`, `get_speed_kmh/ms()`, `get_rpm()`, `get_gear()`, `get_slip()`, `get_x/z()`, `get_heading()`, `get_rotation_y()`, `get_steer_angle()`, `get_throttle_applied()`, `get_brake_applied()`, `get_lap()`, `get_total_laps()`, `get_race_time()`, `get_lap_time()`, `get_last_lap()`, `get_best_lap()`, `get_total_time()`, `get_lap_times()`, `get_progress()`, `get_lateral()`, `get_track_position()`, `is_off_track()`, `is_race_started()`, `is_finished()`, `get_wall_hits()`, `get_physics_steps()`, `get_track_points()`, `get_track_length()`, `get_half_width()`, `get_helper_version()`.

Every run logs `[racer3d-native] RaceNative ready | gdext 0.5.6 (API 4.7) on Godot 4.8-... | circuit 584.79 m, 585 centreline points, 120 native physics ticks/s`, lap events and periodic telemetry — proof that Godot is executing Rust code. Controls lock is honoured before autopilot, so the car really sits on the grid with 0 km/h during the countdown and the timer only starts after crossing the line.

Rebuild after editing Rust or `blender/track_def.py`:

```bash
python3 tools/gen_track_data.py        # only if track_def.py changed
cd rust && cargo build --release
```

---

## Verification (all logs in `docs/`)

Environment used: macOS arm64, Godot `4.8.stable.official.6b1d9928d`, Blender `5.3.1`, rustc/cargo `1.99.1`, godot-rust `0.5.6`.

| Check | Command | Result | Log |
| --- | --- | --- | --- |
| Autopilot 3-lap race, headless | `Godot --headless --path . --script scripts/test_race.gd` | **ok=true** — 3 laps, total **84.075 s**, best **27.808 s**, lap times `28.458 / 27.808 / 27.808`, 0 wall hits, 10,244 native steps, signals `lap_completed`×3 + `race_finished` received | `docs/test_race.log` |
| Manual physics, headless | `Godot --headless --path . --script scripts/test_controls.gd` | **ok=true** — locked grid 0.00 km/h; 133.4 km/h after 4 s full throttle; steering right/left turns heading; handbrake slip 3.33 vs 1.52 m/s; braking 122.3→1.61 km/h; barrier impact `wall_hit`×1, 109.8→73.2 km/h, recovers to 90.4 km/h | `docs/test_controls.log` |
| Windowed run with 9 screenshots | `Godot --path . --resolution 1280x720 -- --shots=.../screenshots` | 9 PNGs, `DONE (9 screenshots) total=84.075 best=27.808 wall_hits=0`, exit 0, no errors | `docs/screenshots_run.log` |
| Headless main-scene smoke (`--demo`) | `Godot --headless --path . --quit-after 1400 -- --demo` | countdown, GO, line crossing, `race_started` signal; no errors | `docs/demo_headless.log` |
| One-command re-check | `./scripts/verify.sh` | rebuilds dylib, re-imports, runs both tests, greps `RESULT ok=true` | — |
| GDScript fallback parity (Web backend) | `Godot --headless --path . --script scripts/test_controls.gd -- --gd` / `test_race.gd -- --gd` (or `./scripts/verify.sh --with-gd`) | **ok=true**, byte-identical metrics to the Rust runs (84.075 s / 27.808 s / 10,244 steps; 133.4 km/h; 3.33 vs 1.52 m/s; 73.2 → 90.4 km/h) | `docs/test_race_gd.log`, `docs/test_controls_gd.log` |
| Web build in real browser (local, headless Chrome + CDP) | `node tools/web_smoke.mjs http://127.0.0.1:8123/ docs/web_checks` | **ok: true**, 0 JS errors, 0 failed requests; menu → click START → countdown → hold `W` manual 137.5 km/h → `P` autopilot 3 laps in 83.775 s (best 27.808 s, 0 wall hits) → `C` hood cam → results 1:23.767 → `R` restart; 7 screenshots | `docs/web_checks/` |
| GitHub Pages deploy | push to `main` → Actions "Deploy Web build to GitHub Pages" | run 50628040880: **success** (build + deploy, 58 s); live files at https://racer3d.fun: index.html 200, index.js 200, index.pck 200 (37,398,340 B), index.wasm 200 (32,012,415 B), CNAME 200 (`racer3d.fun`) | `docs/dns_status.txt` |
| Live browser play-through on **https://racer3d.fun** | `node tools/web_smoke.mjs https://racer3d.fun/ docs/web_checks_live` | **ok: true**, 0 JS errors, 0 failed requests; manual `W` 137.7 km/h; autopilot 3 laps 83.750 s, best 27.808 s; `R` restart; 7 screenshots | `docs/web_checks_live/` |
| DNS / TLS | `dig` A/AAAA/NS/www, `openssl s_client`, `curl -I` | A = 185.199.108–111.153; AAAA = 2606:50c0:800{0,1,2,3}::153; www CNAME → suj1e.github.io; cert `CN=racer3d.fun` (Let's Encrypt, SAN +www, until 2027-03-20); http & www 301 → https; `https_enforced=true` | `docs/dns_status.txt` |

Screenshot-run timeline confirming correct order now: `[main] GO` → 02 screenshot (0 km/h, N, lap 0) → `START/FINISH crossed at speed 50.6 km/h -> lap 1/3 timing started` → later shots.

---

## Rebuilding everything from source

```bash
# assets + textures + renders (Blender 5.3; ~2-3 min)
./scripts/build_assets.sh              # or --no-renders
# native library (Rust 1.99)
(cd rust && cargo build --release)
# Godot import + play
/Applications/Godot.app/Contents/MacOS/Godot --headless --path . --import
./run.sh
```

The first asset import and the `.glb` extraction steps create `.godot/` and `assets/models/*_{albedo,normal,rough,decal}.png`; both are git-ignored and regenerated automatically.

`blender/gen_textures.py` renders decal text through Blender's Python using system fonts (DIN Condensed / DIN Alternate, macOS). The generated textures and the UI fonts are bundled, so neither playing the game nor re-importing it needs Blender or those fonts.

---

## Known limitations / honest notes

- **Single-car time attack.** There are no AI opponents or race positions; "3 laps, best lap, total time" is the competition. The autopilot is a competent demo driver, not a tuned racing AI.
- **No audio.** No engine/sound effects or music are implemented.
- **Physics is a flat 2D vehicle model** (longitudinal/lateral/yaw on the track plane) with a fixed 120 Hz step; it does not simulate suspension travel, weight transfer visuals, jumps or 3D roll/pitch of the body. Kerbs/grass and barriers are the only surface/track interactions.
- **gdext API level 4.7 on Godot 4.8.** Loads and runs fine (logs confirm), but it is not a native 4.8 binding since none exists upstream yet.
- **macOS-only verification.** Built and tested on macOS arm64; Windows/Linux paths are listed in the `.gdextension` but untested.
- **Blender renders are EEVEE** (with ray-traced reflections enabled), sun + custom sky gradient; no HDRI/Cycles final renders. Environments (hills, trees, grandstand spectators) are deliberately stylised and lower-detail than the hero car.
- **UI fonts** are macOS system fonts (DIN family + Andale Mono) bundled into `assets/fonts/`; they are not redistributable for commercial use — fine for this prototype, replace them for distribution.
- Screenshot run was done windowed on a real Metal device; the headless test compares simulated numbers, not pixels.
- **Web build** uses the GDScript fallback under the Compatibility (WebGL2) renderer: no SSAO / screen-space AA (not available there), softer shadows and slightly flatter clearcoat than the desktop Forward+ build; same gameplay, physics numbers and UI. It downloads ~70 MB on first load. The desktop build is unchanged (Rust gdext, Forward+). Custom-domain TLS cannot be issued until `racer3d.fun` DNS points at GitHub Pages.

## License

MIT — see [LICENSE](LICENSE).
