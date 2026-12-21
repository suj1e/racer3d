# RACER3D — GT Sprint

A small, complete 3D racing-game prototype built end-to-end with three tools:

- **Blender 5.3** procedurally authors the hero car and the full circuit environment (PBR materials, procedural textures, .blend sources).
- **Godot 4.8** (Forward+, Metal on macOS) runs the game: scene assembly, sky/sun lighting, cameras, start lights, HUD, timing board and results sheet.
- **Rust + godot-rust/gdext 0.5.6** (`racer3d_native`, compiled `cdylib` loaded through `racer3d_native.gdextension`) owns the real vehicle physics, circuit localisation, barrier collisions, lap/timing logic, HUD telemetry and an autopilot.

You drive a yellow GT3-style car for **3 laps** of the **584.8 m, 8-turn RACER3D Raceway**, with a grandstand, pit lane, timing tower, tyre walls, kerbs, floodlights and hills.

**▶ Play in the browser: https://racer3d.fun** (GitHub Pages, custom domain, HTTPS enforced). `http://` and `www.` redirect to it, and https://suj1e.github.io/racer3d/ redirects to the custom domain. The Web build runs entirely in WebGL2 and uses a GDScript port of the native simulation — see [Web version](#web-version-github-pages).

**⬇ Desktop installers — v0.1.1:** [GitHub Releases](https://github.com/suj1e/racer3d/releases/tag/v0.1.1) ·
macOS universal `.dmg` · Windows x64 setup `.exe` · Linux x86_64 `.AppImage` — see [Desktop installers](#desktop-installers-macos--windows--linux) and [Versioning & releases](#versioning--releases-01x).

See **[CHANGELOG.md](CHANGELOG.md)** for release highlights (0.1.1 adds the procedural forest, synthesized audio, touch/mobile UI, quality presets and Web PWA).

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

### Desktop installers (macOS / Windows / Linux)

The latest tagged release is **[v0.1.1](https://github.com/suj1e/racer3d/releases/tag/v0.1.1)**, built by `.github/workflows/desktop.yml` on the three native GitHub runners (Rust gdext compiled per platform, Godot 4.8 desktop export):

| Platform | Installer asset | Size | SHA-256 |
| --- | --- | --- | --- |
| macOS 11+ (universal: Apple Silicon + Intel) | [`RACER3D-0.1.1-macos-universal.dmg`](https://github.com/suj1e/racer3d/releases/download/v0.1.1/RACER3D-0.1.1-macos-universal.dmg) | 108,030,045 B (103 MB) | `cf16bb37d8a3aad168449c34198c0c81ffa9708962fae1c5f37c3ecbfb982a38` |
| Windows 10/11 x64 | [`RACER3D-0.1.1-windows-x64-setup.exe`](https://github.com/suj1e/racer3d/releases/download/v0.1.1/RACER3D-0.1.1-windows-x64-setup.exe) | 69,370,435 B (66 MB) | `13cf4f9c863b3f5cd506faaeba53f722e74e38d0f601c6b552420f30d373f3e9` |
| Linux x86_64 | [`RACER3D-0.1.1-linux-x86_64.AppImage`](https://github.com/suj1e/racer3d/releases/download/v0.1.1/RACER3D-0.1.1-linux-x86_64.AppImage) | 70,228,472 B (67 MB) | `23ce92be045951da64b2f69ce0adbf156ac2efbdb5cd65df25f9e219e038c323` |

All three assets plus `SHA256SUMS.txt` are attached to the GitHub Release (release published 2026-12-21T05:17:17Z, tag `v0.1.1` at commit `752ecb8`; verified with `sha256sum -c` against the downloaded assets and `gh release view`, evidence in `docs/checks_release/`). Every package contains the **Rust native library** (`libracer3d_native.dylib` / `racer3d_native.dll` / `libracer3d_native.so`) and `.gdextension`, the Godot 4.8 export (Forward+), the Godot assets/fonts and `LICENSE`; renders, screenshots, Blender sources and docs are excluded (`.gdignore`).

**macOS** — open the DMG and drag **RACER3D** onto *Applications*. The app is **ad-hoc signed, not notarized** (no Apple Developer ID for this prototype): on first launch right-click → **Open**, or `xattr -dr com.apple.quarantine /Applications/RACER3D.app`. It is a universal binary (`arm64` + `x86_64`), including a universal Rust dylib (`lipo`).

**Windows** — run `RACER3D-0.1.1-windows-x64-setup.exe` (Inno Setup, per-user install under `%LOCALAPPDATA%\Programs\RACER3D`, Start-menu shortcut, optional desktop shortcut, uninstaller; no admin rights required). Unsigned: if SmartScreen appears choose **More info → Run anyway**.

**Linux** — `chmod +x RACER3D-0.1.1-linux-x86_64.AppImage && ./RACER3D-0.1.1-linux-x86_64.AppImage`. If FUSE is unavailable (or on Ubuntu 24.04 AppArmor restrictions) use `./RACER3D-0.1.1-linux-x86_64.AppImage --appimage-extract-and-run`; the desktop entry/icon are bundled.

**What the pipeline verifies (run [50636115159](https://github.com/suj1e/racer3d/actions/runs/50636115159), all jobs green):**
`meta` resolves the version from `VERSION`; each platform job restores caches (Godot templates, Rust `target`), builds the gdext library (`cargo build --release --locked`; macOS builds `aarch64-apple-darwin` + `x86_64-apple-darwin` and `lipo`s them), imports, exports with the matching preset, **runs the exported app headless** and greps for `[racer3d-native] RaceNative ready | gdext 0.5.6`, `[main] GO`, `START/FINISH crossed`, `signal race_started` (proving the native Rust library is found and the race loop starts), prints SHA-256 and uploads artifacts (`RACER3D-<ver>-{macos,windows,linux}`). macOS additionally checks `CFBundleShortVersionString == VERSION`, ad-hoc codesigns and mounts the finished DMG (checking the app + `/Applications` symlink). Windows additionally checks `FileVersion == 0.1.1.0`, silently installs the Inno Setup package, reruns the same headless smoke from the *installed* files and uninstalls. Linux extracts the finished AppImage (`--appimage-extract`) and runs the smoke through the extracted `AppRun`. The `release` job downloads all three artifacts, writes `SHA256SUMS.txt` and creates/updates the GitHub Release (only for tag pushes, or `workflow_dispatch` with `make_release=true`).

**Local check of the CI-built macOS DMG:** the dispatch-run artifact was downloaded, its `shasum` matched, mounted read-only (Applications symlink present), `codesign --verify --deep --strict` valid (`Identifier=fun.racer3d.game`, signature=adhoc), dylib is a `x86_64 arm64` fat binary, `CFBundleShortVersionString=0.1.0`, headless smoke from the mounted image loaded `RaceNative` (`gdext 0.5.6`) and crossed the start line, and a full **windowed 3-lap autopilot run** (`--resolution 1280x720 -- --shots=...`) finished with 9 screenshots, `DONE total=84.075 best=27.808 wall_hits=0` (Metal 4.0 Forward+ on Apple M1 Max). The published **release** DMG was downloaded again from the release URL, verified against the release `SHA256SUMS.txt` (`shasum -c` OK), mounted, ad-hoc signature + universal dylib + headless start-line smoke repeated OK. Evidence: `docs/desktop_macos_dmg/` (screenshots + logs), `docs/desktop_ci_run_50636115159.txt`, `docs/desktop_installers.txt`.

### Web version (GitHub Pages)

- **URL:** **https://racer3d.fun** (live; Pages custom domain `racer3d.fun`, HTTPS enforced). `http://racer3d.fun` and `https://www.racer3d.fun` 301 → `https://racer3d.fun`; https://suj1e.github.io/racer3d/ 301 → `racer3d.fun`. TLS: Let's Encrypt certificate `CN=racer3d.fun` (SAN `racer3d.fun`, `www.racer3d.fun`), valid 2026-12-20 → 2027-03-20, auto-renewed by GitHub Pages.
- **Deployment:** `.github/workflows/pages.yml` runs on every push to `main` (and on manual dispatch): installs Godot 4.8 + Web export templates on the runner (templates cached), runs `--import`, exports the **Web** preset (`export_presets.cfg`, single-threaded, `gl_compatibility` renderer override for web), copies `CNAME` (`racer3d.fun`) into the artifact and deploys with `actions/deploy-pages`. The Pages site is configured as **Source: GitHub Actions** (`build_type=workflow`); the workflow needs no Rust build (first deploy: run 50628040880, 58 s, success). Final DNS/TLS/Pages evidence is archived in `docs/dns_status.txt`.
- **Browser runtime:** `RaceNative` (gdext dylib) cannot load in a browser. godot-rust 0.5.6 only offers an experimental `experimental-wasm-nothreads` feature and would need an Emscripten toolchain, so the Web build uses **`scripts/race_native_gd.gd`** — a line-for-line GDScript port of `rust/src/lib.rs` (same engine/brake/grip model, barrier collision, lap timing, autopilot, signals and getters, sharing the generated `scripts/track_data.gd`). `scripts/main.gd` picks Rust whenever `ClassDB.class_exists("RaceNative")` is true (desktop), otherwise the GDScript node. **Desktop still runs the Rust dylib.**
- **Parity:** `test_controls.gd -- --gd` and `test_race.gd -- --gd` produce identical numbers to the Rust runs (133.4 km/h, handbrake 3.33 vs 1.52 m/s, wall 14.3 m/s → 73.2 → 90.4 km/h; race 84.075 s, best 27.808 s, steps 10,244). In-browser telemetry runs in real time (1 s of sim per 1 s wall clock).
- **Live verification:** headless Chrome played the deployed https://racer3d.fun end-to-end: menu → click START RACE → countdown → hold `W` 4 s (137.7 km/h manual) → `P` autopilot → `C` hood camera → 3 laps in 83.750 s (best 27.808 s, 0 wall hits) → results → `R` restart, with **0 JS errors / 0 failed requests**. Artifacts: `docs/web_checks_live/` (7 screenshots, `web_console.log`, `web_summary.json`). Same test against a local export: `docs/web_checks/`.
- **Cost:** first load fetches `index.wasm` (~32 MB) + `index.pck` (~40 MB on the live build); no SharedArrayBuffer / COOP-COEP headers required (single-threaded). The 0.1.1 build also ships a PWA manifest, icons and service worker.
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

### Versioning & releases (`0.1.x`)

Version rule: **`0.1.x`** (currently `0.1.1`, patch increments: `0.1.2`, …). Single source of truth: the repo-root **`VERSION`** file (`0.1.1`). `tools/sync_version.py` propagates it to the files Godot reads and the UI displays:

| Place | Key / usage |
| --- | --- |
| `VERSION` | authoritative string, `0.1.1` |
| `project.godot` | `application/config/version="0.1.1"` (synced; also shown in-game) |
| `export_presets.cfg` | macOS `CFBundleShortVersionString`/`CFBundleVersion` (`0.1.1`), Windows `FILEVERSION`/`PRODUCTVERSION` (`0.1.1.0`) |
| UI | menu footer `V0.1.1 / GODOT 4.8 / GODOT-RUST GDEXT 0.5.6 / 120 HZ` and results header `CHEQUERED FLAG / V0.1.1` (read from `application/config/version`) |
| package names / tags | `RACER3D-<ver>-{macos-universal.dmg,windows-x64-setup.exe,linux-x86_64.AppImage}`, tag `v<ver>` |

```bash
# 1. bump patch version (writes VERSION + syncs project.godot & export_presets.cfg)
python3 tools/sync_version.py --set 0.1.2
# 2. commit, tag, push -> desktop.yml builds 3 installers and publishes Release v0.1.2
git commit -am "Release v0.1.2"
git tag v0.1.2
git push --follow-tags
```

Rules enforced by `.github/workflows/desktop.yml`:
- **Tag push `v0.1.*`** → builds all three packages and creates/updates the GitHub Release for that tag. The tag must equal `VERSION` (`v0.1.1` ↔ `VERSION=0.1.1`); otherwise the `meta` job fails and tells you to run `sync_version.py --set`.
- **Manual test build** (no release): `gh workflow run desktop.yml -f version=0.1.1 -f make_release=false` — artifacts only, downloadable from the run page. `version` may be any `0.1.x` for build-only tests (syncs the files in the CI workspace only).
- **Manual release**: bump/push `VERSION` first, then `gh workflow run desktop.yml -f make_release=true` (only allowed for the current `VERSION`; creates tag+release at `main` HEAD if needed).
- `python3 tools/sync_version.py --check` verifies sync (run by CI and safe to use in local checks).
- Ordinary pushes to `main` do **not** trigger desktop builds; the Web Pages workflow is independent and unchanged.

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
| Mute / unmute audio | `M` |
| Master volume (8 steps) | `-` / `=` |
| Cycle graphics preset AUTO → HIGH → MED → LOW | `G` |
| Cycle touch controls AUTO → ON → OFF | `T` |
| Toggle fullscreen | `F11` |

Menu: **01 START RACE**, **02 HOW TO PLAY**, **03 QUIT**. On the results sheet: **01 RACE AGAIN**, **02 BACK TO MENU**, **03 QUIT** (also `R`, `Esc`, `Q`). The menu, results sheet and in-race HUD (top-right under the minimap) carry clickable/tappable audio controls (speaker button + 8 volume segments), and the menu also has **GFX** and **TOUCH** buttons.

**Touch controls:** on phones/touch devices (or with `--touch`) the countdown/race HUD shows large translucent pads: **◀ ▶ steering** bottom-left, **GAS / BRAKE / DRIFT** bottom-right, **AUTO / CAM / MENU** centre-bottom. Multi-touch is supported (hold GAS while steering, etc.); DRIFT is the handbrake, AUTO toggles the autopilot assist. The same pads can be driven with a mouse for desktop testing. See [Mobile, touch & responsive UI](#mobile-touch--responsive-ui).

### Gameplay / rules

1. Start Race → 3.35 s countdown with the gantry's red start lights, then **GO** (lights out). Controls are locked on the grid by the Rust extension (`controls_locked`) until GO.
2. The car is placed 9 m before the start line; race/lap timing starts on the first crossing of the line (grid → race is not timed).
3. 3 laps. A lap completes at each start/finish crossing, producing `lap_completed(lap, time, best)`; the third crossing fires `race_finished(total, best)` and the results screen.
4. Kerbs give slightly less grip; grass is slow and low-grip; Armco / tyre walls reflect the car, scrub speed proportional to impact and realign its yaw. Only genuine impacts emit `wall_hit` (throttled); leaning on a barrier does not stop the car.
5. Handbrake lowers rear lateral grip so the car slides (drift), at the cost of speed.
6. The results screen shows total time, best lap, all lap times (best highlighted), laps and barrier contact count.

The autopilot (`P`) is a pure-pursuit steering + curvature-based braking driver computed inside the Rust extension; it runs the same physics as the player (used for the menu attract camera, the `--demo` flag and the headless race test — around 27.8 s per lap).

---

## Trees & forest

The circuit environment no longer bakes faceted blob trees into `track.glb`. Instead:

- `blender/build_trees.py` procedurally authors **8 prototypes** (`Oak_A`, `Oak_B`, `Maple`, `Birch`, `Pine_A`, `Pine_B`, `Cypress`, `Bush`) into `assets/models/trees.glb` (+ `blender/trees.blend`): tapered/bent trunks with root flare and buttress roots, branching limbs + secondary/tertiary twigs (real tube geometry UV-mapped for bark), a lumpy dark canopy core, and dense **crossed leaf-sprig cards** mapped into the 4×4 leaf atlas. Broadleaf sprigs are used for oak/maple/birch, needle sprays for pine, upward sprays for cypress, low bushy clusters for shrubs.
- `tools/gen_tree_textures.py` (numpy) generates the tiling bark albedo/normal/roughness, birch bark albedo/normal, foliage core and the 4×4 RGBA leaf-sprig atlas (4 broadleaf variants, 4 needle sprays, 4 shrub clusters; hand-shaped pointed leaves with midribs/veins and alpha transparency).
- `scripts/trees.gd` overrides the prototype materials in Godot with those PBR textures (alpha-scissor, double-sided, backlight foliage, vertex-colour tint) and scatters **227 near trees/bushes + 190 distant forest trees** as **chunked MultiMeshes** (96 m near / 160 m far chunks → frustum/range culling, only 147 draw chunks instead of per-tree nodes). Every instance gets a random yaw, non-uniform scale, height variation and subtle tint (olive/golden/oak, dark conifer, cool birch...). Placement is deterministic: a trackside belt outside the barriers, infield clumps, wider site scatter plus an understory of 62 bushes, and a distant forest belt on the hills — all respecting the track clearance and pit/grandstand keep-out boxes.
- Quality tiers hide the far forest, cut near-tree visibility distance and disable tree shadow casting on LOW (mobile default); see [Graphics quality presets](#graphics-quality-presets). Trees are static (no wind sway) and non-colliding.

## Audio

All sounds are synthesized from scratch by `tools/gen_audio.py` (pure Python stdlib → 16-bit WAV, 13 files, ~3.5 MB total, committed under `assets/audio/`):

| Effect / loop | File | Behaviour |
| --- | --- | --- |
| Engine | `engine_loop.wav` (2 s loop) | pitch follows RPM (`0.52 → 2.55×`), loudness follows throttle/load; audible from countdown, fades after finish, silent in menu |
| Tyre scrub / drift squeal | `tire_skid.wav` (1.4 s loop) | gated by lateral slip (>0.9 m/s) and handbrake at speed |
| Off-track gravel/grass | `offtrack_loop.wav` (1.2 s loop) | gated by `is_off_track()` + speed |
| Wind rush | `wind_loop.wav` (3 s loop) | rises with speed, pitch shifts with km/h |
| Outdoor ambience | `ambient_loop.wav` (8 s stereo loop) | breeze + sparse FM bird chirps + faint insects; louder in menu |
| Music bed | `music_loop.wav` (24 s stereo loop, 120 BPM, Am–F–C–G) | synthwave kick/snare/hats/bass/pad/pluck; louder in menu & results, ducked under the engine during racing |
| Barrier collision | `collision.wav` | thump + noise burst + metal partials; volume scales with `wall_hit` strength, random pitch |
| UI | `ui_click.wav`, `ui_confirm.wav` | menu navigation / start |
| Countdown / lap / finish | `countdown_beep.wav`, `countdown_go.wav`, `lap_chime.wav`, `finish_fanfare.wav` | one beep per start light, GO chord, lap two-tone chime, arpeggio + held chord + bell shimmer |

`scripts/audio.gd` creates buses **Music, Engine, Tires, Ambience, SFX** (nominal offsets under Master), six dedicated looping `AudioStreamPlayer`s and an 8-player pooled one-shot SFX set. Master volume (8 segments) and mute persist in `user://racer3d_settings.cfg` (`[audio] master/muted`). Hooks: `main.gd` countdown lights → beep, GO → go, `lap_completed` → lap chime, `race_finished` → fanfare, `wall_hit` → collision; the UI widgets, `M`, `-`/`=` and mouse/touch all drive the same director. The audio loop was verified headless via `scripts/test_audio.gd` (streams/buses/playing state, mute/volume persistence, bus dB, dynamic engine/music levels, all one-shots).

**Web autoplay unlock:** browsers start `AudioContext` suspended until a user gesture. `export_presets.cfg` → `html/head_include` injects a small before-load script that keeps every `AudioContext` created and resumes it synchronously on the first `pointerdown/touchstart/touchend/mousedown/click/keydown`; `audio.gd` additionally calls that hook and waits ~0.12 s before starting the loops. Before any tap the loops stay silent (`browser autoplay guard active`), after the first tap `[audio] unlocked` is logged and the browser context moves `suspended → running` (asserted in the mobile Chrome smoke test).

## Mobile, touch & responsive UI

- **Detection:** AUTO mode uses `(pointer: coarse)` or a mobile UA with touch points on Web, `OS.has_feature("mobile")`, or `DisplayServer.is_touchscreen_available()`; desktop Chrome on touch laptops is *not* treated as touch unless the primary pointer is coarse. The first real screen touch also flips AUTO to ON; `T` cycles AUTO/ON/OFF (persisted). `--touch` / `--no-touch` and `?touch=on|off|auto` override for testing.
- **Touch pads:** `ui.gd` tracks multi-touch by `InputEventScreenTouch` index (not just the emulated mouse stream) and drives `main.touch_throttle/brake/steer/handbrake`, merged with the keyboard in `_physics_process`. Pads/wiggle values are sized in logical pixels ≥ 80–116 px; utility buttons are separate hit targets. Mouse fallback ignores Godot's `device == -1` emulated-mouse events (which arrive *before* the touch event) so touches never get stuck.
- **Responsive layout:** `main.gd` listens for viewport size changes and switches `Window.content_scale_size` between **1280×720** (landscape) and **720×1280** (portrait) with stretch `canvas_items` + `expand`, so text stays the same CSS size in both orientations. HUD anchors itself to actual safe insets and turns into a compact scaled layout on narrow widths (`W/900` scale), lifting the instrument cluster and status tags above the touch pedals; the menu becomes full-width and vertically centred in portrait; results use a dedicated stacked layout with large bottom action rows; wide/touch results use a 3-button horizontal action bar. Help overlay adapts to a single-column compact layout in portrait.
- **Safe area / DPI:** `ui.gd` reads `DisplayServer.get_display_safe_area()` relative to the window size and pads all edges (menu, HUD, results, widgets); `allow_hidpi=true` and Web canvas DPR scaling are enabled; project orientation is `sensor` (6) so landscape and portrait are both allowed. (On Web without `viewport-fit=cover` the browser's own layout viewport already avoids notches; the default shell keeps that safe behaviour.)
- **Touch verification:** `scripts/test_mobile.gd` runs headless with injected `InputEventScreenTouch` + real mouse events: throttle drives the car (18 km/h after 55 physics frames), multi-touch GAS+LEFT/right works, brake/drift/auto/cam/menu buttons work, axes reset on release, touch layout fits both landscape 1280×720 and portrait 720×1558 viewports, and all quality tiers apply. Windowed low-quality touch screenshots for 844×390 and 390×844 are archived in `docs/checks_mobile/touch_landscape/` and `touch_portrait/` (layouts, screenshots, logs).

### Web PWA

The Web export preset enables PWA support: manifest + icons (`assets/icons/icon-{144,180,512}.png` generated from `icon.svg`), standalone display, any orientation, offline page and a service worker (`index.service.worker.js`), mobile texture compression (`vram_texture_compression/for_mobile=true`, `import_etc2_astc=true`) alongside desktop compression, and `?quality=low|medium|high|auto` URL overrides. The headless-Chrome mobile run asserts manifest + service-worker presence, `dpr=2`, a 844×390 CSS viewport and 0 JS errors / 0 failed requests. PWA install/offline-cache updates were not manually exercised on a physical device.

## Graphics quality presets

Press `G`, click **GFX** in the menu, or use `--quality=auto|high|medium|low` / `?quality=low`; the preference persists in `[display] quality` of `user://racer3d_settings.cfg`. AUTO resolves to: native desktop → HIGH, Web without coarse pointer → MEDIUM, mobile/touch Web or native mobile → LOW.

| Preset | Sun shadows | Shadow atlas | MSAA | SSAO | Glow | 3D resolution scale | Far forest | Near tree shadows |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **HIGH** | on, 4 splits, 260 m, blur 1.2 | 4096² | 4× | on | on | 1.00 | visible, range 760 m | on |
| **MEDIUM** | on, 2 splits, 165 m, blur 1.6 | 2048² | 2× | off | on | 0.84 | visible, range 460 m | on |
| **LOW** | off | 1024² | off | off | off | 0.68 | hidden | off |

Near-tree chunks are distance-culled at 520 / 300 / 165 m for HIGH / MEDIUM / LOW. Switch state is logged as `[quality] active=... shadows=... atlas=... msaa=... 3d_scale=... far_trees=...`; `test_mobile.gd` asserts every tier.

## Screenshots (actual game, 1280×720, Godot 4.8 Forward+ — refreshed on Windows 11 D3D11)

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
│   ├── ui.gd                   fully custom-drawn responsive UI (menu, how-to-play, HUD, minimap,
│   │                           countdown lights, GO, results, audio/GFX/TOUCH widgets, touch pads,
│   │                           safe-area insets)
│   ├── audio.gd                audio director: buses, 6 loops + pooled SFX, telemetry mix, Web unlock
│   ├── trees.gd                chunked MultiMesh forest scatter + PBR/leaf-atlas materials + quality
│   ├── test_race.gd            headless 3-lap autopilot race test
│   ├── test_controls.gd        headless manual physics test (throttle/steer/handbrake/brake/wall)
│   ├── test_audio.gd           headless audio director test (streams/buses/mute/volume/mix/triggers)
│   ├── test_mobile.gd          headless mobile test (multi-touch injection, mouse fallback, quality tiers,
│   │                           portrait/landscape content scale, safe-area/layout bounds)
│   ├── race_native_gd.gd       GDScript port of the Rust RaceNative (used by the Web build)
│   ├── track_data.gd           generated centreline for the GDScript fallback (same source)
│   ├── build_assets.sh         regenerate textures, GLBs, .blend and renders with Blender
│   └── verify.sh               rebuild Rust + import + run both headless tests (--with-gd adds fallback parity tests)
├── export_presets.cfg          Godot export presets: Web (single-thread, GL Compatibility, gdext excluded),
│                               macOS (universal), Windows Desktop (x64), Linux (x86_64)
├── VERSION                     single source of the version (0.1.x rule; currently 0.1.1)
├── packaging/                  windows/RACER3D.iss (Inno Setup), linux/{AppRun,racer3d.desktop}, README
├── CNAME                       racer3d.fun (custom domain for GitHub Pages)
├── .github/workflows/pages.yml   CI: Godot 4.8 Web export -> GitHub Pages (Actions)
├── .github/workflows/desktop.yml CI: 3 desktop installers on tag v0.1.* / dispatch -> artifacts + GitHub Release
├── rust/                       gdext crate `racer3d_native` (Cargo.toml, Cargo.lock, src/)
│   ├── src/lib.rs              RaceNative class: physics, collisions, timing, autopilot, signals
│   └── src/track_data.rs       generated centreline (585 points) from blender/track_def.py
├── blender/
│   ├── track_def.py            single source of truth for circuit geometry
│   ├── gen_textures.py         procedural seamless PBR textures -> assets/textures/
│   ├── text_render.py          Crisp text decals (tyre sidewalls) via Blender/EEVEE
│   ├── build_car.py            procedural GT3 car -> car.blend + assets/models/car.glb
│   ├── build_track.py          procedural circuit + pit/grandstand/gantry/barriers/hills -> track.blend + track.glb (no baked trees)
│   ├── build_trees.py          8 procedural tree/shrub prototypes + leaf cards -> trees.blend + assets/models/trees.glb
│   ├── render_car.py / render_track.py   EEVEE beauty renders -> renders/
│   └── car.blend, track.blend, trees.blend  saved Blender 5.3.1 sources (materials, cameras, lights)
├── assets/
│   ├── models/car.glb, track.glb, trees.glb
│   ├── textures/               generated PBR maps (albedo/normal/roughness), decals + bark/birch/foliage_core/leaf_atlas
│   ├── audio/                  13 synthesized WAVs (loops, SFX, music) + .import files
│   ├── icons/                  PWA icons 144/180/512 generated from icon.svg
│   └── fonts/                  DINCondensedBold.ttf, DINAlternateBold.ttf, AndaleMono.ttf
├── tools/gen_track_data.py     track_def.py -> rust/src/track_data.rs + scripts/track_data.gd
├── tools/gen_tree_textures.py  numpy PNG generator -> bark*, foliage_core, leaf_atlas
├── tools/gen_audio.py          pure-Python audio synthesizer -> assets/audio/*.wav
├── tools/sync_version.py       VERSION -> project.godot + export_presets.cfg (--set / --version / --check)
├── tools/web_smoke.mjs         headless-Chrome CDP desktop end-to-end test of the exported Web build
├── tools/web_mobile_smoke.mjs  headless-Chrome mobile emulation + real CDP touch test (PWA/audio/touch)
├── renders/                    EEVEE beauty renders (car, track)
├── screenshots/                actual gameplay screenshots (9)
├── docs/                       REPORT.md + captured verification logs + checks_tests/, checks_audio/,
│                               checks_mobile/, checks_web_desktop/, checks_web_mobile/ (browser runs)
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
- red/white kerbs on the main corners, grass run-off, distant hills, large ground plane; trees are no longer baked here — `blender/build_trees.py` exports 8 prototypes to `assets/models/trees.glb` and `scripts/trees.gd` scatters 227 near + 190 far trees/bushes as chunked MultiMeshes (detailed bark, branch geometry, leaf-atlas cards, per-instance tint/scale/rotation, quality-aware),
- Armco barriers with posts on both sides, outside tyre walls (stacked textured tyres) at the major corners,
- start/finish gantry: truss, signage, five start-light pods (lit red during countdown from GDScript),
- pit lane entry/exit, concrete pit wall with sponsor boards, pit building with canopy, garage doors, glazing and timing tower with LED board, grandstand with stepped terrace, seats, spectators, roof, columns and catch fence,
- floodlight poles with lamp heads, sun + custom gradient sky in Godot.

### Procedural textures (`blender/gen_textures.py` → `assets/textures/`)

Tileable/decals: `asphalt_{albedo,normal,rough}`, `grass_{albedo,normal}`, `carbon_{albedo,normal,rough}`, `tire_tread_{albedo,normal,rough}`, `tire_sidewall_{albedo,normal}`, `curb_{albedo,normal}`, `checker_albedo`, `concrete_{albedo,normal,rough}`, `rubber_decal` (RGBA). Text decals are rendered through Blender (EEVEE) with bundled DIN fonts.

Tree set (`tools/gen_tree_textures.py`, numpy): `bark_{albedo,normal,rough}` (512×1024 tiling ridges/fissures with moss & lichen), `bark_birch_{albedo,normal}`, `foliage_core.png` (dense canopy mottle), `leaf_atlas.png` (1024² RGBA, 4×4 cells: 8 broadleaf sprigs, 4 conifer needle sprays, 4 shrub clusters) — assigned in `scripts/trees.gd` by prototype material name.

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

Original verification environment: macOS arm64, Godot `4.8.stable.official.6b1d9928d`, Blender `5.3.1`, rustc/cargo `1.99.1`, godot-rust `0.5.6`. The tree/audio/mobile update rows below were verified on **Windows 11 x64** with Godot `4.8.stable.official.6b1d9928d`, Blender `5.3.1`, rustc/cargo `1.100.1` (MSVC), Chrome `159.0.8154.59`; Web export templates `4.8.stable` (web_* only) installed locally.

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
| Desktop workflow (dispatch test build) | Actions run [50636115159](https://github.com/sujie/racer3d/actions/runs/50636115159) (`workflow_dispatch`, `version=0.1.0`, no release) | **success** — macOS 591 s (cold two-target Rust build), Linux 124 s, Windows 170 s; artifacts `RACER3D-0.1.0-{macos,windows,linux}`; app/exe/AppImage headless smokes all logged `RaceNative ready | gdext 0.5.6` + `GO` + `START/FINISH crossed` + `signal race_started`; Windows silent-install smoke + uninstall passed | `docs/desktop_ci_run_50636115159.txt` |
| CI-built macOS `.dmg` tested locally | mount + `codesign --verify --deep --strict` + `lipo -info` + headless smoke + windowed `--shots` run | hash/size match artifact (103,630,679 B); universal dylib (`x86_64 arm64`); ad-hoc signature valid; plist 0.1.0; headless smoke reaches `race_started`; windowed run: 9 shots, `DONE total=84.075 best=27.808 wall_hits=0` | `docs/desktop_macos_dmg/` |
| GitHub Release v0.1.0 | push tag `v0.1.0` (on `bb2ad95`) → desktop.yml tag run [50637941085](https://github.com/suj1e/racer3d/actions/runs/50637941085) → `gh release view v0.1.0` | **success** (meta 8 s, Linux 121 s, Windows 177 s, macOS 516 s, release 22 s); published 2026-12-20T14:41:47Z, not draft/prerelease, 4 assets at [Releases/tag/v0.1.0](https://github.com/suj1e/racer3d/releases/tag/v0.1.0): 3 installers (sizes/hashes above) + `SHA256SUMS.txt`; release DMG downloaded from the public URL, `shasum -c` OK, mounted and smoke-tested locally | `docs/desktop_installers.txt` |
| DNS / TLS | `dig` A/AAAA/NS/www, `openssl s_client`, `curl -I` | A = 185.199.108–111.153; AAAA = 2606:50c0:800{0,1,2,3}::153; www CNAME → suj1e.github.io; cert `CN=racer3d.fun` (Let's Encrypt, SAN +www, until 2027-03-20); http & www 301 → https; `https_enforced=true` | `docs/dns_status.txt` |
| Trees rebuild + forest scatter (Windows 11) | `blender -b --python blender/build_track.py`; `python tools/gen_tree_textures.py`; `blender -b --python blender/build_trees.py`; windowed `--shots=screenshots` | track.glb re-exported without trees (247,220 verts / 222,470 polys, 38 mats); trees.glb 1.12 MB, 8 prototypes, 29,576 proto tris; `[trees] built: near=227 far=190 chunks=147` in ~0.2 s; 9 fresh 1280×720 screenshots + `DONE total=84.075 best=27.808 wall_hits=0`; 0 errors/warnings | `screenshots/`, `docs/screenshots_run.log` |
| Audio director (Windows 11, Godot 4.8) | `Godot --headless --path . --script scripts/test_audio.gd` | **ok=true** — 6 loop + 7 SFX streams, 5 buses, all loops playing; master 0.5 → −6.02 dB, mute + persistence, beep/collision/lap/finish triggers, engine −17.5 dB idle → −5.5 dB racing, pitch 0.58 → 2.12, music −6.4 → −11.7 dB ducking, finish fade −17.4 dB | `docs/checks_audio/test_audio.txt` |
| Mobile / touch / quality (Windows 11, headless) | `Godot --headless --path . --script scripts/test_mobile.gd` | **ok=true** — LOW hides far trees/shadow/MSAA/SSAO/glow and sets 3D scale 0.68; injected touch GAS `throttle_applied=1.00`, 18.0 km/h after 55 physics steps; multi-touch GAS+LEFT/RIGHT, brake, DRIFT handbrake, auto/cam/menu buttons; mouse fallback; HIGH/MEDIUM/LOW apply correctly; content scale 1280×720 ↔ 720×1280; UI 1280×720 ↔ 720×1558; touch layouts in bounds in both orientations | `docs/checks_mobile/test_mobile.txt` |
| Touch UI screenshots (Windows 11, native Rust, LOW) | windowed `--resolution 844x390 -- --touch --quality=low --shots=...` and `390x844` | landscape: `[display] touch_active=true`, `[display] content_scale_size` stays 1280×720, 9 shots, `DONE total=84.075 best=27.808`; portrait: `content_scale_size=(720, 1280) window=(390, 844)`, 9 shots, same `DONE`; 4 representative PNGs each archived | `docs/checks_mobile/touch_landscape/`, `docs/checks_mobile/touch_portrait/` |
| Existing physics/race tests on Windows 11 (native Rust + GDScript fallback) | `Godot --headless --path . --script scripts/test_controls.gd [-- --gd]`; `test_race.gd [-- --gd]` | **ok=true** for all four — native `RaceNative ready | gdext 0.5.6 (API 4.7)`; controls 133.4 km/h, handbrake 3.33 vs 1.52 m/s, barrier 14.3 m/s → 73.2 → 90.4 km/h; race 84.075 s, best 27.808 s, 10,244 steps, 0 wall hits, lap times 28.458/27.808/27.808; GDScript parity identical | `docs/checks_tests/` |
| Web build smoke on final export (desktop Chrome 159, headless + CDP) | `node tools/web_smoke.mjs http://127.0.0.1:8123/ docs/checks_web_desktop` | **ok: true**, 0 errors, 0 failed requests; AUTO:MED (no touch: pointer_coarse=false, maxTouch=10 ignored), audio locked before gesture → `[audio] unlocked` after click, manual W 142.0 km/h, autopilot 3 laps 83.517 s (best 27.808, 0 wall hits), hood cam, results, `R` restart; 7 screenshots | `docs/checks_web_desktop/` |
| **Mobile Web** smoke (844×390 CSS, DPR 2, mobile UA, CDP multi-touch, no autoplay flag) | `node tools/web_mobile_smoke.mjs http://127.0.0.1:8123/ docs/checks_web_mobile` | **ok: true**, 0 errors, 0 failed requests; `touch_detected=true touch_active=true`, AUTO:LOW (`shadows=false msaa=0 3d_scale=0.68 far_trees=false`); PWA manifest + service worker registered; audio guard blocks before touch, first tap unlocks **AudioContext suspended → running**, mute/unmute widgets (`mute=true/false`); touch START RACE → countdown → GAS + LEFT multi-touch drive 54.3 km/h telemetry → AUTO button autopilot → 3 laps 89.025 s (wall_hits=1) → results → touch BACK TO MENU; 9 screenshots | `docs/checks_web_mobile/` |
| **GitHub Release v0.1.1** (tag push) | merge/push `main` at `752ecb8` → tag `v0.1.1` push → desktop.yml run [50732975576](https://github.com/suj1e/racer3d/actions/runs/50732975576) | **success** — meta/Linux/Windows/macOS/Release all green; `Resolve version: OK 0.1.1`; DMG + AppImage + Windows installer built; Windows built exe `FileVersion=0.1.1.0`, silent install smoke logs `RaceNative ready | gdext 0.5.6`, `[main] GO`, `START/FINISH crossed at speed 50.6 km/h`; macOS plist version 0.1.1, bundle native gdext smoke passed, DMG created; release published 2026-12-21T05:17:17Z (draft=false, prerelease=false) at [Releases/tag/v0.1.1](https://github.com/suj1e/racer3d/releases/tag/v0.1.1) with 3 assets + `SHA256SUMS.txt`; downloaded assets verified: DMG 108,030,045 B `cf16bb37…` / EXE 69,370,435 B `13cf4f9c…` / AppImage 70,228,472 B `23ce92be…` | `docs/checks_release/` |
| Pages 0.1.1 deploy + live site | push `main` → pages.yml run [50732971136](https://github.com/suj1e/racer3d/actions/runs/50732971136); `node tools/web_smoke.mjs https://racer3d.fun/ ...` | **success** (build+deploy green); https://racer3d.fun/index.html 200 with new audio hook, PWA manifest 200, PCK 200; live menu screenshot shows `V0.1.1 / GODOT 4.8 WEB / GDSCRIPT FALLBACK / 120 HZ`; live smoke **ok: true**, 0 errors / 0 failed requests, AUTO:MED, manual 143.4 km/h, audio unlock, autopilot 3 laps 83.508 s (best 27.808 s, 0 wall hits), restart pass | `docs/checks_release/web_live_011_*` |

Screenshot-run timeline confirming correct order now: `[main] GO` → 02 screenshot (0 km/h, N, lap 0) → `START/FINISH crossed at speed 50.6 km/h -> lap 1/3 timing started` → later shots.

---

## Rebuilding everything from source

```bash
# assets + tree textures + tree GLB + audio + renders (Blender 5.3; ~1 min + renders)
./scripts/build_assets.sh              # or --no-renders; PYTHON needs numpy for gen_tree_textures.py
# native library (Rust; MSVC on Windows / clang on macOS)
(cd rust && cargo build --release)     # use `cargo build` for the editor binary's debug feature
# Godot import + play
/Applications/Godot.app/Contents/MacOS/Godot --headless --path . --import
./run.sh
```

The first asset import and the `.glb` extraction steps create `.godot/` and `assets/models/*_{albedo,normal,rough,decal}.png`; both are git-ignored and regenerated automatically. `scripts/build_assets.sh` now also runs `tools/gen_tree_textures.py`, `blender/build_trees.py` and `tools/gen_audio.py` (see `scripts/build_assets.sh --no-renders`). `blender/build_car.py` / `build_track.py` prefer the bundled DIN fonts (`assets/fonts/`) so circuit/car GLBs also rebuild on Windows/Linux; `blender/gen_textures.py` still uses system DIN fonts for tyre-sidewall decals (existing generated textures are committed, so no Blender is needed just to play or re-import).

For headless verification on any platform:

```bash
GODOT=/path/to/Godot ./scripts/verify.sh            # native physics/race + audio + mobile tests
GODOT=/path/to/Godot ./scripts/verify.sh --with-gd  # also GDScript fallback parity
```

---

## Known limitations / honest notes

- **Single-car time attack.** There are no AI opponents or race positions; "3 laps, best lap, total time" is the competition. The autopilot is a competent demo driver, not a tuned racing AI.
- **Audio is procedurally synthesized.** `tools/gen_audio.py` generates all loops/SFX/music as 16-bit WAV (no recorded samples, no OGG compression); it is tuned by levels/logic tests and bus peak measurements, not by a studio listening pass. Web audio needs one user gesture (any tap/key) before it unlocks, per browser autoplay policy.
- **Physics is a flat 2D vehicle model** (longitudinal/lateral/yaw on the track plane) with a fixed 120 Hz step; it does not simulate suspension travel, weight transfer visuals, jumps or 3D roll/pitch of the body. Kerbs/grass and barriers are the only surface/track interactions.
- **gdext API level 4.7 on Godot 4.8.** Loads and runs fine (logs confirm), but it is not a native 4.8 binding since none exists upstream yet.
- **Platform verification.** The original baseline was tested on macOS arm64; this update was verified on Windows 11 x64 (native Rust gdext debug/release builds, GDScript fallback, windowed D3D11/Forward+ runs and headless-Chrome Web exports). macOS/Linux desktop packages and **physical phones/tablets were not re-tested** — mobile Web was exercised through Chrome mobile emulation with real CDP touch events, windowed 844×390/390×844 runs and injected multi-touch; safe-area insets were structurally verified but no notched device was available. PWA install/offline update and real-device audio output/quality are likewise unverified.
- **Blender renders are EEVEE** (with ray-traced reflections enabled), sun + custom sky gradient; no HDRI/Cycles final renders. Hills, grandstand spectators and barrier hardware remain stylised; the **trees** are now detailed procedural prototypes (bark PBR + leaf-atlas cards + branch geometry) but are static (no wind animation) and instanced without per-tree collision.
- **UI fonts** are macOS system fonts (DIN family + Andale Mono) bundled into `assets/fonts/`; they are not redistributable for commercial use — fine for this prototype, replace them for distribution.
- Screenshot run was done windowed on a real Metal device; the headless test compares simulated numbers, not pixels.
- **Desktop packages are unsigned / unnotarized** (no Apple Developer ID, no Windows code-signing cert): macOS requires right-click → Open or clearing the quarantine attribute on first launch; Windows SmartScreen may prompt. Linux AppImage may need `--appimage-extract-and-run` where FUSE/AppArmor blocks it. Nothing guarantees Gatekeeper/SmartScreen silence.
- **Desktop verification limits:** macOS was fully tested locally (mounted CI DMG, windowed 3-lap run + headless smoke) on Apple Silicon; the `x86_64` slice of the universal build is compiled and lipo'd but not run on Intel hardware here. Windows and Linux were validated in CI only (headless smoke of the exported app, installer install/uninstall, AppImage extract+smoke) — **no interactive GUI session** was exercised on those runners. Linux AppImage assumes a Vulkan/GL 3.3 capable driver for Forward+; VMs/remote desktops without it may need `--rendering-driver opengl3` (untested). macOS app is 181 MB unpacked / DMG 99 MB; Windows installer 59 MB; AppImage 63 MB.
- **Web build** uses the GDScript fallback under the Compatibility (WebGL2) renderer: no SSAO / screen-space AA (not available there); shadows/glow exist on HIGH/MEDIUM and are off on LOW (mobile/touch AUTO default), with MSAA and 3D resolution scale applied per preset; same gameplay, physics numbers and UI. Final export is ~74 MB (`index.pck` ~44.7 MB + `index.wasm` ~32 MB), plus 9.6 MB PWA/worklet assets; audio is ~3.5 MB of the PCK. The desktop build still uses Rust gdext + Forward+ whenever the native library is present (this update did not change the Rust crate). Pages workflow (`pages.yml`) remains the deploy path; pushing a feature branch does not deploy.

## License

MIT — see [LICENSE](LICENSE).
