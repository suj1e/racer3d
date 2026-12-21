# RACER3D 0.1.1 — GT Sprint

Native desktop builds of RACER3D **0.1.1** (version rule `0.1.x`, source: `VERSION` file).
Play in the browser: https://racer3d.fun

## Downloads

| Platform | Asset | Notes |
| --- | --- | --- |
| macOS (universal: Apple Silicon + Intel) | `RACER3D-0.1.1-macos-universal.dmg` | Open the DMG, drag **RACER3D** to Applications. The app is ad-hoc signed but **not notarized**: first launch right-click → **Open**, or `xattr -dr com.apple.quarantine /Applications/RACER3D.app`. |
| Windows 10/11 x64 | `RACER3D-0.1.1-windows-x64-setup.exe` | Inno Setup installer (per-user, no admin needed). Unsigned: if SmartScreen appears choose **More info → Run anyway**. |
| Linux x86_64 | `RACER3D-0.1.1-linux-x86_64.AppImage` | `chmod +x` then run. If FUSE is unavailable: `--appimage-extract-and-run`. Needs a GL 3.3 / Vulkan capable driver (Forward+ renderer). |

`SHA256SUMS.txt` lists the SHA-256 of all three packages.

## What's inside

- Godot **4.8** desktop export, Forward+ renderer, 1280×720, 120 Hz physics.
- Native vehicle dynamics, barrier collisions, lap/timing logic and autopilot in **Rust** (`racer3d_native`, godot-rust/gdext 0.5.6, API 4.7 bindings running on Godot 4.8).
- Procedurally built Blender 5.3 assets (GT3-style car, 584.8 m circuit with pit, grandstand, gantry and environment).
- 3-lap sprint: menu → start lights → GO → timing/lap HUD → results.

## Highlights in this release

- **Detailed procedural forest** — 8 tree/shrub prototypes (oaks, maple, birch, pines, cypress, bush) with tapered trunks, root flare, branching limbs, bark PBR textures and crossed leaf-atlas cards, instanced as chunked MultiMeshes (227 near + 190 distant trees/bushes with per-instance scale, rotation and tint).
- **Complete audio system** — synthesized engine (RPM/throttle reactive), tyre scrub, off-track rumble, wind, ambience birds, music loop, collision, UI, countdown, lap and finish sounds; Music/Engine/Tires/Ambience/SFX buses; mute + 8-step volume widgets on menu/results/HUD, `M` mute and `-`/`=` volume.
- **Touch/mobile UI** — multi-touch steering pad + GAS/BRAKE/DRIFT + AUTO/CAM/MENU on-screen controls, mouse fallback, safe-area insets, responsive portrait/landscape layouts and HUD.
- **Graphics quality presets** — AUTO / HIGH / MEDIUM / LOW (`G` or menu GFX button) adjusting shadows, shadow atlas, MSAA, SSAO, glow, 3D resolution scale and forest density/shadows.
- Keyboard controls: W/S or arrows throttle/brake, A/D or arrows steer, Space handbrake, C camera, P autopilot, R restart, Esc menu, M mute, -/= volume, G graphics, T touch UI, F11 fullscreen.

## Browser version

Play the same 0.1.1 build at **https://racer3d.fun** (WebGL2 / GDScript fallback with PWA support and touch controls). The Web build automatically uses LOW quality on touch phones and MEDIUM on desktop browsers; `?quality=high` or the in-game GFX control overrides it.

## Verify checksums

```bash
sha256sum -c SHA256SUMS.txt
```

The three packages are built from tag `v0.1.1` by `.github/workflows/desktop.yml`. Unsigned builds: Gatekeeper/SmartScreen warnings are expected; see the table above.

