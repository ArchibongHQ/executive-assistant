// Executive Assistant desktop shell (Tauri 2).
//
// The shell is deliberately thin: it loads the exact same single-file
// dashboard as the hosted Space page (../app/index.html, wired via
// `frontendDist` in tauri.conf.json). All logic lives in the
// deterministic core and the approval API; the shell only adds what a
// browser tab cannot do — local files, offline documents, OS keychain.
//
// Native commands below are stubs with honest errors until the local
// registers (cars / house / documents vault) land. No command sends,
// deletes, pays or submits anything: high-risk actions stay behind the
// approval queue and the owner's token, same as everywhere else.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use serde::Serialize;

#[derive(Serialize)]
struct ShellInfo {
    shell: &'static str,
    version: &'static str,
    ui: &'static str,
}

/// Lets the dashboard show "desktop shell" state instead of guessing.
#[tauri::command]
fn shell_info() -> ShellInfo {
    ShellInfo {
        shell: "tauri",
        version: env!("CARGO_PKG_VERSION"),
        ui: "app/index.html (same file as hosted dashboard)",
    }
}

/// Placeholder for the offline documents vault. Returns an honest
/// not-implemented error rather than pretending a file was stored.
#[tauri::command]
fn vault_store(_path: String) -> Result<String, String> {
    Err("documents vault not implemented yet — see docs/PHASE3-DESKTOP.md".into())
}

fn main() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![shell_info, vault_store])
        .run(tauri::generate_context!())
        .expect("error while running Executive Assistant desktop shell");
}
