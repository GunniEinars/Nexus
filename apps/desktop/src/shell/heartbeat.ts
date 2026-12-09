// D157 (owner rule APPSMOKE): once per app start, after the local API answered with the project list, tell the
// desktop shell that the window, the webview, the app code and the API all work. The updater's smoke check launches
// the installed app the way the shortcut does and waits for this report before an update counts as done.
let sent = false;

export async function reportHeartbeat(projects: number): Promise<void> {
  if (sent || typeof window === "undefined" || !("__TAURI_INTERNALS__" in window)) return;
  sent = true;
  try {
    const { invoke } = await import("@tauri-apps/api/core");
    await invoke("app_heartbeat", { apiOk: true, projects });
  } catch {
    sent = false; // retried on the next successful load
  }
}
