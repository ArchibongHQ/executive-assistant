# Desktop shell (Tauri 2) — same UI, local superpowers

The desktop app is a thin Tauri shell around `../app/index.html` — the exact
same single file that runs as the hosted dashboard. One UI to maintain, two
places it runs. The shell exists for what a browser tab cannot do: local
files, the offline documents vault, car/house registers, OS keychain for
the owner's token.

## Prerequisites

- Rust stable (`rustup`), Node is **not** required (no frontend build step —
  `frontendDist` points straight at `../app`)
- Tauri CLI: `cargo install tauri-cli --version "^2"`
- Platform webview: Windows = WebView2 (preinstalled on Windows 11),
  macOS = WKWebView (built in), Linux = `libwebkit2gtk-4.1-dev` +
  `libappindicator3-dev` + `librsvg2-dev` + `patchelf`
- Icons before first bundle: put a 1024×1024 PNG at `icons/source.png`, run
  `cargo tauri icon icons/source.png` (generates every size in
  `tauri.conf.json`). The scaffold ships without icon binaries on purpose.

## Develop

```bash
cargo tauri dev        # window loads ../app/index.html, hot-reloads on edit
```

## Build installers

```bash
cargo tauri build      # release build + bundles for the host OS
```

Outputs land in `src-tauri/target/release/bundle/`:

| OS | Installer outputs |
|---|---|
| Windows | `msi/Executive Assistant_0.1.0_x64_en-US.msi`, `nsis/Executive Assistant_0.1.0_x64-setup.exe` |
| macOS | `macos/Executive Assistant.app`, `dmg/Executive Assistant_0.1.0_aarch64.dmg` (or `x64`) |
| Linux | `deb/executive-assistant_0.1.0_amd64.deb`, `appimage/executive-assistant_0.1.0_amd64.AppImage`, `rpm/…` |

Cross-compiling installers is not supported by Tauri: build each OS on that
OS (or a CI matrix with one runner per OS). Attach the installers to the
GitHub Release — distribution is the Release, deployment is the hosted
dashboard; the repo itself never deploys anything.

## Signing (before public distribution)

- **Windows:** code-signing certificate; unsigned installers trip
  SmartScreen. Configure `bundle.windows.certificateThumbprint` or sign in CI.
- **macOS:** Apple Developer ID + notarization
  (`APPLE_CERTIFICATE`, `APPLE_ID`, `APPLE_PASSWORD` env in CI). Unsigned
  builds are blocked by Gatekeeper for other users.
- **Linux:** no signing gate; publish checksums with the Release.

## Security posture

- CSP locked to `'self'` (+ inline style/script, because the dashboard is
  one self-contained file; no external assets, ever)
- Capabilities: `core:default` only — no filesystem/shell plugins until a
  phase earns them, one permission at a time
- Native commands never send/delete/pay/submit; high-risk actions stay
  behind the approval queue + owner token, identical to the hosted UI
- Secrets in the OS keychain or env/vault, never in config files or the repo

## Status

Scaffold: window + `shell_info` command + honest `vault_store` stub that
errors until the documents vault lands. Not yet compiled in this staging
pass — first `cargo tauri build` needs Rust + icons (above) on a machine
per OS.
