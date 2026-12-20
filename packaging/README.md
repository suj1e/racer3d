# Desktop packaging

RACER3D ships three native desktop packages built by `.github/workflows/desktop.yml`
on every `v0.1.*` tag (and on manual `workflow_dispatch`). The version comes from
the repository-root `VERSION` file (rule `0.1.x`) via `tools/sync_version.py`.

| Platform | Godot preset | Rust library | Package | File name |
| --- | --- | --- | --- | --- |
| macOS (universal: arm64 + x64) | `macOS` | `libracer3d_native.dylib` (lipo universal) | `.app` → ad-hoc signed → `.dmg` with Applications symlink | `RACER3D-<ver>-macos-universal.dmg` |
| Windows x64 | `Windows Desktop` | `racer3d_native.dll` | Inno Setup (`packaging/windows/RACER3D.iss`) | `RACER3D-<ver>-windows-x64-setup.exe` |
| Linux x86_64 | `Linux` | `libracer3d_native.so` | AppDir + `appimagetool` (`packaging/linux/`) | `RACER3D-<ver>-linux-x86_64.AppImage` |

The macOS app and the Windows installer are **not code-signed** (no Apple Developer ID /
Windows code-signing certificate is available for this prototype):

- macOS: right-click the app → **Open**, or run `xattr -dr com.apple.quarantine /Applications/RACER3D.app`.
  The app itself is ad-hoc signed (`codesign --sign -`) so Apple Silicon loads it, but Gatekeeper
  still shows the "unidentified developer" prompt for downloaded copies.
- Windows: SmartScreen may show "Windows protected your PC" → **More info → Run anyway**.

The Web build (`export_presets.cfg` preset `Web`) is separate and deployed by `.github/workflows/pages.yml`.
Renders/screenshots/blender sources are excluded from desktop packages automatically via `.gdignore`.
