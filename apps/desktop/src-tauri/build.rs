// R22GO (owner condition on R22A): every app command is declared here, so Tauri requires an explicit permission for
// each one. capabilities/default.json grants them to the local `main` window only (no remote URLs), so no remote or
// loaded content can invoke a command such as `credential_set`. A new command must be added here AND granted there.
const COMMANDS: &[&str] = &[
    "api_get", "api_post_command", "api_post_attachment", "api_remote_confirm", "api_preview_control", "dcc_control", "dcc_project",
    "credential_services", "credential_set", "credential_remove", "api_subscribe", "api_unsubscribe",
    "terminal_open", "terminal_write", "terminal_resize", "terminal_close", "terminal_close_project",
    "terminal_close_all", "terminal_list", "app_heartbeat", "owner_action",
];

fn main() {
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(tauri_build::AppManifest::new().commands(COMMANDS)))
        .expect("failed to run tauri-build");
}
