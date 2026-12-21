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

---

# Part 2 — Web build, GitHub Pages & custom domain racer3d.fun (final)

## 10. Outcome

| Item | Final state |
| --- | --- |
| Live URL | **https://racer3d.fun/** — HTTP/2 200, valid Let's Encrypt cert `CN=racer3d.fun` (SAN `racer3d.fun`, `www.racer3d.fun`; 2026-12-20 → 2027-03-20), HTTPS enforced |
| Redirects | `http://racer3d.fun` → 301 `https://racer3d.fun/`; `https://www.racer3d.fun` → 301 `https://racer3d.fun/`; `https://suj1e.github.io/racer3d/` → 301 `http://racer3d.fun/` (which 301s to HTTPS) |
| Repo / commit (code + workflow) | `suj1e/racer3d` @ `400bace` (public, `main`); this report/README update is a follow-up docs commit |
| Pages | Source: **GitHub Actions** (`build_type=workflow`); custom domain `racer3d.fun`; `https_enforced=true`; `https_certificate.state=approved`; deploys via `.github/workflows/pages.yml` + `actions/deploy-pages@v4` |
| First workflow run | https://github.com/suj1e/racer3d/actions/runs/50628040880 — **success** (build + deploy, 2026-12-20 12:56:53Z → 12:57:51Z, 58 s) |
| DNS | A `185.199.108/109/110/111.153`; AAAA `2606:50c0:8000::153`, `8001::153`, `8002::153`, `8003::153`; `www` CNAME `suj1e.github.io`; NS `dns15/dns16.hichina.com` (registrar Alibaba Cloud / HiChina) — verified via 8.8.8.8, 1.1.1.1 and Cloudflare DoH |
| Web runtime | Single-threaded Godot 4.8 Web export, WebGL2 **GL Compatibility** renderer, no COOP/COEP needed; **GDScript fallback** (`scripts/race_native_gd.gd`) instead of gdext; desktop unchanged (Rust) |
| Evidence | `docs/web_checks/` (local export), `docs/web_checks_live/` (live https://racer3d.fun), `docs/dns_status.txt`, `docs/test_race_gd.log`, `docs/test_controls_gd.log` |

## 11. Web export setup

- **Export templates:** none were installed (`~/Library/Application Support/Godot/export_templates` was empty). Downloaded `Godot_v4.8-stable_export_templates.tpz` (1,351,038,273 bytes) from `github.com/godotengine/godot-builds` release `4.8-stable`, extracted the `web_*` templates + `version.txt` (`4.8.stable`) into `~/Library/Application Support/Godot/export_templates/4.8.stable/`.
- **`export_presets.cfg`** — preset `Web`, platform `Web`, `variant/thread_support=false` (uses `web_nothreads_release` template, works on static hosts without COOP/COEP), `export_filter=all_resources`, `exclude_filter="scripts/test_*.gd, racer3d_native.gdextension, racer3d_native.gdextension.uid, .godot/extension_list.cfg"` so the browser build does not try to load the desktop dylib.
- **`project.godot`** — `rendering/renderer/rendering_method.web="gl_compatibility"`, `anti_aliasing/quality/screen_space_aa.web=0` (FXAA is Forward+/Mobile only and logs a warning in Compatibility; desktop keeps FXAA + Forward+).
- **Artifacts (local export):** `index.html` 5,440 B, `index.js` 282,807 B, `index.wasm` 32,012,415 B, `index.pck` 37,413,552 B (~70 MB first load). The Pages artifact has `index.pck` 37,398,340 B (Linux runner export) and the CI-written `CNAME`/`.nojekyll`; `web/` is git-ignored.
- Godot's web export warning `No wasm32 library for res://racer3d_native.gdextension` is resolved by excluding the `.gdextension` from the Web pack; console output is now completely clean (no errors, no warnings).

## 12. Rust gdext in the browser — evaluation & decision

- gdext **0.5.6** has only an **experimental** `experimental-wasm-nothreads` Cargo feature (`godot-core/Cargo.toml`), no stable wasm32 target support. Building it needs an Emscripten toolchain (`wasm32-unknown-emscripten`, emsdk not installed here), a compatible Godot web GDExtension loader (single-threaded only, flagged experimental upstream) and a WASM side-module packaging step in the export. That is high-risk and not a supported path, so it was not used.
- **Chosen approach — GDScript fallback:** `scripts/race_native_gd.gd` is a line-for-line port of `rust/src/lib.rs` (`extends Node`, identical signals, getters, physics constants and equations: engine/brake/drag/downforce/grip circle, handbrake drift, off-track/kerb modifiers, barrier collision with restitution + scrub + yaw realignment + `wall_hit` cooldown, start/finish crossing, lap/best/total timing, autopilot, telemetry). It reads the centreline from `scripts/track_data.gd`, generated by `tools/gen_track_data.py` from the same `blender/track_def.py` (the Rust table is unchanged). A ±12-segment localised nearest-point search keeps the 120 Hz loop cheap; position and telemetry are identical.
- **Backend selection:** `scripts/main.gd::_setup_native()` uses `ClassDB.instantiate("RaceNative")` whenever `ClassDB.class_exists("RaceNative")` (all desktop runs/exports with the dylib built), otherwise `load("res://scripts/race_native_gd.gd").new()`. UI labels switch too: desktop menu shows `GODOT-RUST GDEXT 0.5.6 / 120 HZ NATIVE PHYSICS`, Web shows `GODOT 4.8 WEB / GDSCRIPT FALLBACK / 120 HZ FIXED PHYSICS`, and the how-to-play text describes the right backend.
- **Parity tests (headless, `-- --gd`):**
  - `test_controls -- --gd`: `RESULT ok=true off_events=1 steps=741`; same numbers as Rust (locked 0.00 km/h, 133.4 km/h after 4 s, steering 0.107 / −0.029 rad, handbrake slip 3.33 vs 1.52 m/s, 122.3→1.61 km/h, impact 14.3 m/s, 73.2 → 90.4 km/h, 1 hit).
  - `test_race -- --gd`: `RESULT ok=true finished=true laps=3 wall_hits=0 physics_steps=10244 total=84.075 best=27.808`, lap_times `[28.458, 27.808, 27.808]` — identical to Rust. Logs: `docs/test_controls_gd.log`, `docs/test_race_gd.log`.
  - `./scripts/verify.sh --with-gd` runs Rust tests and the GDScript parity tests. Plain `./scripts/verify.sh` on the final tree: `ALL CHECKS PASSED` (desktop still logs `[racer3d-native] RaceNative ready | gdext 0.5.6 (API 4.7) on Godot 4.8…`).
- **Desktop regression:** desktop screenshots were regenerated after the changes (9 PNGs, `DONE total=84.075 best=27.808 wall_hits=0`, Rust telemetry); desktop build still Forward+ with the dylib, FXAA and SSAO.

## 13. Browser verification

Tooling: `tools/web_smoke.mjs` drives real headless Google Chrome via the DevTools protocol (no npm deps, Node 22 built-in WebSocket): 1280×720, `--use-angle=metal`; it records `Runtime.consoleAPICalled`, `Runtime.exceptionThrown`, `Log.entryAdded`, network failures, clicks `START RACE`, holds `W` 4 s, presses `P`, `C`, waits for 3 laps + results, presses `R`, and saves screenshots.

| Run | URL | Result |
| --- | --- | --- |
| Local export, Python http.server | `http://127.0.0.1:8123/` | **ok=true**, errors 0, netFailures 0; `Godot Engine v4.8 … OpenGL ES 3.0 (WebGL 2.0) - Compatibility… single-threaded, no GDExtension support`; manual W 137.5 km/h; race 83.775 s, best 27.808 s; 7 shots → `docs/web_checks/` |
| Deployed Pages artifact fetched back through the live host | `https://racer3d.fun/` via Pages IP before cert | **ok=true**, errors 0; manual 137.4 km/h; race 83.775 s; 7 shots |
| **Live site over HTTPS** | **`https://racer3d.fun/`** | **ok=true**, errors 0, netFailures 0; `RaceNative gdext not registered — using GDScript fallback (web build)`; `[racer3d-gd] RaceNative (GDScript web fallback) ready … 585 centreline points, 120 physics ticks/s`; manual W **137.7 km/h**, timing started; `P` autopilot; `C` hood camera; **RACE FINISHED 3 laps in 83.750 s, best 27.808 s, wall hits 0**; results sheet; `R` restart countdown; 7 screenshots + `web_console.log` + `web_summary.json` → **`docs/web_checks_live/`** |

Shots in `docs/web_checks_live/`: `web_01_menu.png`, `web_02_countdown.png`, `web_03_manual_drive.png`, `web_04_hoodcam.png`, `web_05_lap3.png`, `web_06_results.png`, `web_07_restart_countdown.png`. The live build shows the backend labels (`GODOT 4.8 WEB / GDSCRIPT FALLBACK / 120 HZ FIXED PHYSICS`, `GDSCRIPT WEB PHYSICS / 120 HZ FIXED STEP`) and the results sheet shows total `1:23.750`, best `0:27.808`, laps `3`, contact `0`.

Differences vs desktop (Compatibility renderer): no SSAO/FXAA, softer shadows, slightly flatter clearcoat; visuals still hold up in the screenshots. The Web tab is real-time: telemetry `t=` advances 1 s per 1 s wall clock at 120 physics ticks/s.

## 14. CI workflow (`.github/workflows/pages.yml`)

On push to `main` (and `workflow_dispatch`): Ubuntu runner → cache `~/.local/share/godot/export_templates/4.8.stable` (`actions/cache@v4`) → download `Godot_v4.8-stable_linux.x86_64.zip` (67 MB) and, on cache miss, the 1.35 GB templates tpz → `godot --headless --path . --import` → `godot --headless --path . --export-release Web web/index.html` → `cp CNAME web/CNAME`, `touch web/.gdignore web/.nojekyll` → `actions/configure-pages@v5` → `actions/upload-pages-artifact@v3` → deploy job `actions/deploy-pages@v4` (`github-pages` environment). No Rust/cargo step is required. Run 50628040880 succeeded in 58 s (build + deploy).

## 15. DNS, certificate timeline and fixes

1. Registrant: Alibaba Cloud / HiChina, created 2026-12-20, NS `dns15/dns16.hichina.com`; initially no records and registry showed `clientHold` + `addPeriod`; `dig` returned nothing.
2. User added records; first A set came up, then the AAAA set was briefly `2606:50c0:8000::153/154/155/156` — only `8000::153` is a GitHub Pages address. With IPv4-only working, port 80 started answering 200, but TLS stayed on the fallback `CN=*.github.io` cert and GitHub's certificate state was `null`.
3. AAAA records were corrected to `8000::153`, `8001::153`, `8002::153`, `8003::153` (different /64 prefixes). Verified from 8.8.8.8, 1.1.1.1 and Cloudflare DoH.
4. Even with DNS correct, the certificate was not requested automatically within ~8 minutes. **Fix:** via the Pages API the custom domain was cleared (`cname: null`) and set again (`cname: "racer3d.fun"`), which produced `https_certificate.state=authorization_created`. Sequence: 21:23:45 `authorized` → 21:24:07 cert served with `CN=racer3d.fun` and API state `approved`.
5. `https_enforced=true` was then enabled (`html_url=https://racer3d.fun/`); `http://` now 301s to HTTPS, `www` 301s to apex, github.io project URL 301s to the custom domain (it briefly pointed at `http://racer3d.fun/` and still resolves through the HTTPS redirect).
6. GitHub Pages certificate: Let's Encrypt (issuer `YR2`), SAN `racer3d.fun`, `www.racer3d.fun`, valid 2026-12-20 12:25:14Z → 2027-03-20 12:25:13Z; GitHub renews it automatically while DNS keeps pointing at Pages.

No TXT `_github-pages-challenge-suj1e` record was needed (`pending_domain_unverified_at=null`). No registrar credentials/CLI were available locally, so DNS edits were done by the user.

## 16. Web-specific limitations / residual risks

- Browser build is single-threaded WebGL2 and downloads ~70 MB before first play; on slow links the first load takes a while (the Godot boot splash shows progress). No PWA/offline caching is configured.
- Web gameplay runs on the GDScript fallback, not on Rust; the two implementations are verified numerically identical on the test suite, but the GDScript one is slower in raw CPU terms and lives under the Compatibility renderer (no SSAO, no FXAA, softer shadows).
- godot-rust wasm is experimental/unsupported upstream; if it matures, `variant/extensions_support` + a wasm32 gdext build could replace the fallback.
- If the DNS records are later changed (e.g., AAAA reverts to `8000::154…`), certificate renewal or IPv6 reachability can fail; the AAAA prefixes are `8000`, `8001`, `8002`, `8003`.
- `https://suj1e.github.io/racer3d/` redirects to `http://racer3d.fun/` first (GitHub's redirect) and relies on the HTTP→HTTPS redirect that is now enabled.

---

# Part 3 — Desktop installers (macOS / Windows / Linux), version rule 0.1.x

## 17. Version rule & single source

- **Rule:** `0.1.x` (`^0\.1\.[0-9]+$`); current version **`0.1.0`**.
- **Single source:** repository-root `VERSION` (`0.1.0`). `tools/sync_version.py` validates the format and writes it to:
  - `project.godot`: `application/config/version="0.1.0"` (the UI reads it via `ProjectSettings.get_setting("application/config/version")`; menu footer shows `V0.1.0 / GODOT 4.8 / GODOT-RUST GDEXT 0.5.6 / 120 HZ` on desktop, `V0.1.0 / GODOT 4.8 WEB / GDSCRIPT FALLBACK / 120 HZ` on Web, results header `CHEQUERED FLAG / V0.1.0`).
  - `export_presets.cfg`: macOS `application/short_version` & `application/version` → `0.1.0`; Windows `application/file_version` & `application/product_version` → `0.1.0.0`.
- **Script modes:** `--set 0.1.1` (bump VERSION + sync), `--version X` (sync an explicit version without editing VERSION; used by dispatch builds), `--check` (fail if out of sync; run by CI meta job), `--print` (emit `version=` / `tag=` lines; also writes `$GITHUB_OUTPUT`).
- **Bump workflow (documented in README):** `python3 tools/sync_version.py --set 0.1.1` → commit → `git tag v0.1.1` → `git push --follow-tags`. The tag must equal `VERSION`; `desktop.yml`'s `meta` job rejects mismatches.
- **Manual test build:** `gh workflow run desktop.yml -f version=0.1.0 -f make_release=false` (build-only; any `0.1.x`, syncs workspace files only). `make_release=true` only allowed when `version == VERSION` and creates tag+release at `main` HEAD if missing.

## 18. Export presets (desktop) & native libraries

`export_presets.cfg` now contains four presets (Web preset byte-unchanged apart from staying preset.0):

| Preset | Platform | Export path | Key options | Native lib bundled by Godot export |
| --- | --- | --- | --- | --- |
| `macOS` | macOS | `build/macos/RACER3D.app` | `binary_format/architecture=universal`, `codesign/codesign=0` (ad-hoc signed after export by `codesign --force --deep --sign -`), min 10.13 x86_64 / 11.0 arm64 | `Contents/Frameworks/libracer3d_native.dylib` (universal via `lipo`) |
| `Windows Desktop` | Windows Desktop | `build/windows/RACER3D.exe` | `binary_format/architecture=x86_64`, `binary_format/embed_pck=true`, `debug/export_console_wrapper=2` (produces `RACER3D.console.exe` for headless CI smoke), `application/file_version=0.1.0.0` | `racer3d_native.dll` |
| `Linux` | Linux | `build/linux/RACER3D.x86_64` | `binary_format/architecture=x86_64`, `binary_format/embed_pck=true` | `libracer3d_native.so` |
| `Web` | Web | `web/index.html` | unchanged (single-thread GL Compatibility; `.gdextension` excluded) | — (GDScript fallback) |

`racer3d_native.gdextension` already had per-platform paths matching Godot's export copying (`macos.release`, `windows.release.x86_64`, `linux.release.x86_64`); CI builds place the libraries at those exact paths and the export bundles them. The exported `.app` plist executable is `Racer3D` (project name) — the workflow reads `CFBundleExecutable` with PlistBuddy instead of hard-coding.

Local cross-export smoke (macOS host with the official templates installed, placeholder libs): `Windows Desktop` produced `RACER3D.exe` (141.8 MB PE32+ GUI) + `racer3d_native.dll` + `RACER3D.console.exe` (71 KB), `Linux` produced `RACER3D.x86_64` (113.2 MB ELF 64-bit PIE) + `libracer3d_native.so`, both with embedded pck. `macOS` produced `RACER3D.app` (181 MB, `Racer3D` universal Mach-O, `Racer3D.pck` in Resources, dylib in Frameworks).

## 19. Workflow `.github/workflows/desktop.yml`

- **Triggers:** `push.tags: ['v0.1.*']` and `workflow_dispatch` (`version`, `make_release`). Ordinary pushes do not trigger it. `permissions: contents: read` by default; only the `release` job gets `contents: write`.
- **`meta` job:** resolves the version (tag ↔ VERSION check, or dispatch input/VERSION), validates the `0.1.x` regex, runs `sync_version.py --check`, outputs `version`, `tag`, `release` flags; refuses a dispatch release with a version different from `VERSION`.
- **`macos` job (`macos-latest` → `macos-26-arm64` image):** caches `~/Library/Application Support/Godot/export_templates/4.8.stable` (key `godot-export-templates-4.8-macos-v1`) and Rust (`~/.cargo`, `rust/target`). Downloads `Godot_v4.8-stable_macos.<arch>.zip` (Godot 4.8 ships separate arm64/x86_64 zips — first run failed with 404 on the old `macos.universal.zip` name and was fixed by picking the package from `uname -m`), extracts only `templates/macos.zip` + `version.txt` from the 1.35 GB tpz. `rustup target add aarch64-apple-darwin x86_64-apple-darwin`, `cargo build --release --locked --target` both, `lipo -create` → `rust/target/release/libracer3d_native.dylib` (verified fat `x86_64 arm64`). Headless import (ignored exit code — Godot prints benign warnings) + `--export-release "macOS"`, checks dylib inside `Contents/Frameworks`, plist version == VERSION, ad-hoc signs (`codesign --force --deep --sign -`), verifies (`codesign --verify --deep --strict`). **Smoke:** runs the bundle executable headless `--quit-after 1600 --audio-driver Dummy -- --demo`, greps `RaceNative ready | gdext 0.5.6`, `[main] GO`, `START/FINISH crossed`, `signal race_started`. **DMG:** stages app + `Applications -> /Applications` symlink in `$RUNNER_TEMP` (outside the project: an earlier local attempt staged it under `build/dmg`, which made Godot follow the symlink and scan `/Applications`; also added `build/.gdignore` and `build/` to `.gitignore`), `hdiutil create -format UDZO`, mounts it read-only to verify the app + symlink, writes `.sha256`, uploads artifact `RACER3D-<ver>-macos`.
- **`windows` job (`windows-latest`):** caches templates (`~\AppData\Roaming\Godot\export_templates\4.8.stable`, key `...-windows-v1`) + Rust. Uses `Godot_v4.8-stable_win64_console.exe` as `GODOT_BIN` so PowerShell waits and captures output. Extracts `templates/windows_*` with preinstalled 7-Zip. `cargo build --release --locked` (MSVC, ~2.5 min with cache). `--export-release 'Windows Desktop'`; checks `RACER3D.exe` + `racer3d_native.dll`, prints `FileVersion=0.1.0.0` and asserts it starts with `$VER`. **Smoke** runs `RACER3D.console.exe --headless ...` and greps the same markers (needed `debug/export_console_wrapper=2`; value `1` produced no console exe for release exports). **Installer:** preinstalled Inno Setup 6 (`ISCC.exe`, choco fallback), `packaging/windows/RACER3D.iss` (per-user `PrivilegesRequired=lowest`, AppId GUID, Start-menu + optional desktop icon, uninstaller, `license.txt`). **Verify:** silent install `/VERYSILENT /DIR=<runner temp>` → installed files present → run the *installed* `RACER3D.console.exe` headless and grep markers → run uninstaller `/VERYSILENT` → write `.sha256`, upload artifact `RACER3D-<ver>-windows`.
- **`linux` job (`ubuntu-latest`):** installs `librsvg2-bin unzip file`; caches templates (`~/.local/share/godot/export_templates/4.8.stable`, key `...-linux-v1`) + Rust. Downloads the Linux editor zip, extracts `templates/linux_*`. `cargo build --release --locked`, `--export-release "Linux"`, checks binary + `libracer3d_native.so`. **AppImage:** AppDir = `RACER3D.x86_64` + `libracer3d_native.so` + `AppRun` + `racer3d.desktop` (`Categories=Game;` after appimagetool rejected the unregistered `RacingGame`) + `racer3d.png`/`.DirIcon` (rsvg-convert of `icon.svg` at 256 px) + LICENSE; `appimagetool-x86_64.AppImage` from `AppImage/appimagetool` continuous, run with `ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1` (no FUSE on runners). **Verify:** `RACER3D-*.AppImage --appimage-extract` in `$RUNNER_TEMP`, run extracted `AppRun --headless ... --demo`, grep the four markers, write `.sha256`, upload artifact `RACER3D-<ver>-linux`.
- **`release` job (skipped unless tag or `make_release=true`):** downloads the three artifacts with `actions/download-artifact@v4` (`pattern: RACER3D-<ver>-*`, merged), regenerates `SHA256SUMS.txt`, writes release notes (download table, unsigned-build instructions, what's inside, checksum commands), then `gh release create "$TAG" dist/* --title "RACER3D $TAG" --notes-file release_notes.md --verify-tag` for tags (or `--target $GITHUB_SHA` for dispatch releases), or `gh release upload --clobber` if the release already exists, and prints assets.

Caches (verified in logs): `rust-{macos-universal,windows,linux-*}-<Cargo.lock hash>-v1`, `godot-export-templates-4.8-{macos,windows,linux}-v1`, plus the Web templates cache from `pages.yml`. The macOS cold build compiling both Rust targets took 591 s; Linux 124 s; Windows 170 s (incl. installer + silent install/uninstall smokes).

## 20. Verification

### 20.1 Dispatch test build (build-only, no release) — run [50636115159](https://github.com/sujie/racer3d/actions/runs/50636115159)

`gh workflow run desktop.yml -f version=0.1.0 -f make_release=false` at `151d4f1`: **all three platform jobs + meta succeeded**, release job skipped. Downloaded artifacts (`gh run download 50636115159`):

| Artifact | File | Bytes | SHA-256 |
| --- | --- | --- | --- |
| `RACER3D-0.1.0-macos` | `RACER3D-0.1.0-macos-universal.dmg` | 103,630,679 | `1bb0736021533e1810eec1d988babdfb2f93ed8e9b6b61c74b630419b07a714b` |
| `RACER3D-0.1.0-windows` | `RACER3D-0.1.0-windows-x64-setup.exe` | 62,361,928 | `ea63335d06766b921733999aac6047fcc60332caa9e7c2c82ec18b85d59ab136` |
| `RACER3D-0.1.0-linux` | `RACER3D-0.1.0-linux-x86_64.AppImage` | 66,009,592 | `669651d1a3184c6d2772e9f2a7398a2a5798db7dc2480b6e318817d2fc553b87` |

CI log evidence (full extracts in `docs/desktop_ci_run_50636115159.txt`):
- macOS: `Architectures in the fat file: rust/target/release/libracer3d_native.dylib are: x86_64 arm64`; `valid on disk`; smoke `RaceNative ready | gdext 0.5.6 (API 4.7) on Godot 4.8-stable`, `[main] GO`, `START/FINISH crossed at speed 50.6 km/h`, `signal race_started`; DMG created & mounted (`Applications -> /Applications`).
- Linux: `RACER3D-0.1.0-linux-x86_64.AppImage: ELF 64-bit LSB pie executable, x86-64`; extracted AppRun smoke printed `RaceNative ready | gdext 0.5.6`, `[main] GO`, `START/FINISH crossed`, `signal race_started`.
- Windows: `exe FileVersion=0.1.0.0 ProductVersion=0.1.0.0`; `RACER3D.console.exe`; smoke from `build\windows` printed the same four markers; `ISCC` produced `RACER3D-0.1.0-windows-x64-setup.exe`; silent install → installed-file smoke → uninstall all passed.

### 20.2 CI-built macOS DMG tested on the local Apple Silicon Mac

From `/tmp/art_50636/RACER3D-0.1.0-macos/RACER3D-0.1.0-macos-universal.dmg` (downloaded back via `gh run download`):
- `shasum -a 256` = artifact hash above; mounted read-only; `Applications -> /Applications`; `RACER3D.app`.
- `libracer3d_native.dylib` = Mach-O universal (`x86_64 arm64`); `codesign --verify --deep --strict` OK; `codesign -dv`: `Identifier=fun.racer3d.game`, `Signature=adhoc`; `CFBundleShortVersionString=0.1.0`.
- Headless smoke from the mounted image: `[racer3d-native] RaceNative ready | gdext 0.5.6 (API 4.7) on Godot 4.8-stable (official)`, `[main] native node: racer3d_native 0.1.0 | gdext godot 0.5.6`, `[main] GO`, `START/FINISH crossed`, `signal race_started`, exit 0.
- Windowed run from the mounted image (`--resolution 1280x720 -- --shots=...`): 9 screenshots, `[shots] DONE (9 screenshots) total=84.075 best=27.808 wall_hits=0`, `EXIT=0`; menu footer shows `V0.1.0 / GODOT 4.8 / GODOT-RUST GDEXT 0.5.6 / 120 HZ`, results header `CHEQUERED FLAG / V0.1.0`. Screenshots + logs preserved in `docs/desktop_macos_dmg/`.

### 20.3 GitHub Release v0.1.0

Tag `v0.1.0` was pushed on commit `bb2ad95` (docs commit after `151d4f1`); `desktop.yml` tag run **[50637941085](https://github.com/suj1e/racer3d/actions/runs/50637941085)** (2026-12-20T14:32:22Z → 14:41:50Z, conclusion **success**) built the three packages and the `release` job (22 s) published **https://github.com/suj1e/racer3d/releases/tag/v0.1.0** at 2026-12-20T14:41:47Z — public, `draft=false`, `prerelease=false`, latest release. Job durations: meta 8 s, Linux 121 s, Windows 177 s, macOS 516 s (warm caches), release 22 s.

Release assets (`gh release view v0.1.0`, release `SHA256SUMS.txt` fetched from the public URL):

| Release asset | Bytes | SHA-256 |
| --- | --- | --- |
| `RACER3D-0.1.0-macos-universal.dmg` | 103,628,626 | `11d401a3fe68ebefb981878c8446af1264543d96794bf36ab045908edf72371e` |
| `RACER3D-0.1.0-windows-x64-setup.exe` | 62,360,860 | `7df7811abda69fad5c65319bb64af2d5a9b74bd50d1e510bbe0ce3a250de0606` |
| `RACER3D-0.1.0-linux-x86_64.AppImage` | 66,009,592 | `5b35e6eb18c40dd0186b6ec6e163296513a5ab4c80c8b5a88cdf09d4e1dfc382` |
| `SHA256SUMS.txt` | 304 | — |

All four asset URLs return HTTP 200. Builds are **not byte-reproducible** (ad-hoc code signature timestamps / PE timestamps / squashfs metadata): release hashes differ from the dispatch-run artifacts in §20.1 even though the same sources built both. The release DMG itself was downloaded from the public release URL, checked with `shasum -a 256 -c` against the release `SHA256SUMS.txt` (`OK`), mounted (Applications symlink), `codesign --verify --deep --strict` OK, universal dylib `x86_64 arm64`, and the headless smoke from the mounted release image logged `RaceNative ready | gdext 0.5.6`, `[main] GO`, `START/FINISH crossed`, `signal race_started` (exit 0). Release notes were generated by the workflow (`release_notes.md`): download table, unsigned-build guidance, checksum instructions.

### 20.4 Regression checks

- `./scripts/verify.sh` after version/UI changes: `ALL CHECKS PASSED` (Rust desktop `test_controls` ok, `test_race` 84.075 s / 27.808 s / 10,244 steps; native gdext logged).
- `python3 tools/sync_version.py --check`: OK 0.1.0.
- Web Pages unaffected: `pages.yml` runs on both pushes succeeded (50634901119 for `5674422`, 50636105012 for `151d4f1`); the Web export excludes desktop presets' presence from mattering (Web preset untouched; gdextension still excluded from the Web pack). The version string now also appears in the Web UI (`V0.1.0 / GODOT 4.8 WEB / GDSCRIPT FALLBACK / 120 HZ`).

## 21. Limitations / residual risks (desktop)

- **Unsigned / not notarized:** macOS app is ad-hoc signed only → Gatekeeper first-launch requires right-click → Open or removing `com.apple.quarantine`; Windows installer has no Authenticode signature → SmartScreen "More info → Run anyway". No Apple Developer ID / code-signing certificate exists for this project.
- **macOS architecture:** universal app + universal Rust dylib built; locally exercised on Apple Silicon only (x86_64 slice compiled/lipo'd, not executed on Intel hardware). Minimum macOS 11 (arm64) / 10.13 (x86_64) per preset.
- **Windows / Linux are CI-verified only:** headless exported-app smoke, installer silent install + installed smoke + uninstall (Windows), AppImage extract + AppRun smoke (Linux). No interactive GUI/window session was run on those runners and no physical Windows/Linux desktop was used; Forward+ rendering on real Linux GPUs/VM drivers and SmartScreen/UAC UX are untested. Windows build is x64 only; ARM64 Windows not built.
- **Linux AppImage** uses `AppRun` shell script + binary; FUSE users need `libfuse2`; Ubuntu 24.04 AppArmor userns restrictions may require `--appimage-extract-and-run`. AppImage has no update info/zsync; desktop integration relies on the embedded `.desktop` + icon when extracted/integrated.
- **Package size:** macOS `.app` is 181 MB unpacked (99 MB DMG), Windows 59 MB, Linux 63 MB — mostly Godot 4.8 export templates + 37 MB embedded track assets. No delta updates; every release uploads full installers.
- **Version rule is limited to 0.1.x** by the regex (`^0\.1\.[0-9]+$`); bumping to 0.2.x requires updating `tools/sync_version.py` and the tag trigger `v0.1.*`.
- **No signing secrets in CI** — nothing sensitive is stored; the release job uses the default `GITHUB_TOKEN` with job-scoped `contents: write`.
- **Windows installer** installs per-user (lowest privileges, `%LOCALAPPDATA%\Programs\RACER3D`); machine-wide install needs admin via `/ALLUSERS` override (Inno `PrivilegesRequiredOverridesAllowed=dialog` allows choosing it).
- **macOS DMG staging** must stay outside the repository (see §19) to avoid Godot following the `Applications` symlink; the workflow uses `$RUNNER_TEMP`.


---

## Update 2026-12-21 — trees, audio, mobile/touch & PWA

This baseline report is kept as the original record. Three follow-up feature sets are now implemented and documented in `README.md`:

- **Trees** — low-poly blob trees baked into `track.glb` were replaced by 8 procedural prototypes in `assets/models/trees.glb` (`blender/build_trees.py`: bark PBR, branch geometry, root flare, canopy cores, 4×4 leaf-atlas cards) scattered by `scripts/trees.gd` as chunked MultiMeshes (227 near + 190 far trees/bushes, per-instance transform/tint, quality-aware). `track.glb` was re-exported without trees; `blender/build_track.py`/`build_car.py` now use bundled DIN fonts so asset builds work off macOS.
- **Audio** — 13 synthesized WAVs (`tools/gen_audio.py`) and `scripts/audio.gd` buses/loops/pooled SFX/music, telemetry-driven engine/tyre/off-track/wind mix, signal-triggered cues, persisted mute + 8-segment volume controls (menu/results/HUD widgets + `M`, `-`/`=`). Web autoplay is unlocked by a head-injected AudioContext resume hook plus delayed loop start. Verified by `scripts/test_audio.gd` (`docs/checks_audio/test_audio.txt`).
- **Mobile/touch & PWA** — multi-touch steering + GAS/BRAKE/DRIFT + AUTO/CAM/MENU overlays (`scripts/ui.gd`), mouse fallback, safe-area insets, responsive content scale (1280×720 landscape ↔ 720×1280 portrait), compact HUD/help/results layouts, four quality tiers (`G` / GFX widget / `--quality` / `?quality`), PWA manifest + icons + service worker + mobile texture compression + `html/head_include` audio unlock. Verified by `scripts/test_mobile.gd`, windowed touch screenshots (`docs/checks_mobile/`), desktop Web smoke (`docs/checks_web_desktop/`) and mobile-emulated Web smoke with real CDP multi-touch (`docs/checks_web_mobile/`), all passing with 0 JS errors.

The statements above about "no audio" and "~65 trees" describe the original baseline, not the current tree. See `README.md` sections *Trees & forest*, *Audio*, *Mobile, touch & responsive UI*, *Graphics quality presets* and the update rows in its Verification table.

### 0.1.1 release (2026-12-21)

- `VERSION` 0.1.0 → 0.1.1 (`tools/sync_version.py --set 0.1.1`); release commit `752ecb8` ("Release v0.1.1"), tag `v0.1.1` pushed to origin/main.
- `desktop.yml` tag run [50732975576](https://github.com/suj1e/racer3d/actions/runs/50732975576): all jobs success (meta, Linux AppImage, Windows Inno Setup, macOS universal DMG, GitHub Release).
- `pages.yml` push run [50732971136](https://github.com/suj1e/racer3d/actions/runs/50732971136): build + deploy success; live https://racer3d.fun serves 0.1.1 (`V0.1.1` visible in menu footer; live smoke `ok: true`, 0 errors / 0 failed requests, autopilot 3 laps 83.508 s).
- Published GitHub Release [v0.1.1](https://github.com/suj1e/racer3d/releases/tag/v0.1.1) (2026-12-21T05:17:17Z, not draft/prerelease): `RACER3D-0.1.1-macos-universal.dmg` 108,030,045 B / `cf16bb37d8a3aad168449c34198c0c81ffa9708962fae1c5f37c3ecbfb982a38`; `RACER3D-0.1.1-windows-x64-setup.exe` 69,370,435 B / `13cf4f9c863b3f5cd506faaeba53f722e74e38d0f601c6b552420f30d373f3e9`; `RACER3D-0.1.1-linux-x86_64.AppImage` 70,228,472 B / `23ce92be045951da64b2f69ce0adbf156ac2efbdb5cd65df25f9e219e038c323`; plus `SHA256SUMS.txt` (304 B). All three downloaded and verified with `sha256sum -c SHA256SUMS.txt`.
- Evidence: `docs/checks_release/` (`SHA256SUMS.txt`, `release_notes.md`, `release_view.json`, live smoke summary/menu screenshot/console).
