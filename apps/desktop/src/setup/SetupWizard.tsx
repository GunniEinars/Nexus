import { useEffect, useMemo, useState } from "react";
import type { JSX } from "react";
import type { Bridge, OwnerActionResult, ProjectCreateRequest, ToolchainInfo } from "../api/bridge";
import "./SetupWizard.css";

export type CreateMode = ProjectCreateRequest["mode"];

export const ID_RE = /^[a-z0-9][a-z0-9-]{1,39}$/;
export const TEMPLATES = ["python", "node", "android", "rust", "dotnet", "generic"] as const;
export type Template = (typeof TEMPLATES)[number];
export const DEFAULT_INTEGRATION_BRANCH = "nexus/integration";
export const TOOLCHAIN_UNAVAILABLE = "Tool details need a newer NEXUS";
export const TOOLCHAIN_DEBOUNCE_MS = 300;

const TEMPLATE_LABELS: Record<Template, string> = {
  python: "Python",
  node: "Node.js",
  android: "Android",
  rust: "Rust",
  dotnet: ".NET",
  generic: "Generic",
};

const MODE_LABELS: Record<CreateMode, string> = {
  existing: "Use an existing folder",
  clone: "Clone from a URL",
  new: "Start a brand-new project",
};

function modeLabel(mode: CreateMode): string {
  return MODE_LABELS[mode];
}

/** A stable project id suggestion from a folder name, repository name or URL. The owner can edit it. */
export function suggestProjectId(source: string): string {
  const trimmed = source.trim().replace(/[\\/]+$/, "");
  const segment = trimmed.split(/[\\/]/).pop() ?? "";
  return segment
    .replace(/\.git$/i, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 40)
    .replace(/-+$/g, "");
}

function errorText(err: unknown): string {
  return String(err instanceof Error ? err.message : err).slice(0, 300);
}

export function SetupWizard({ bridge, onDone }: { bridge: Bridge; onDone: () => void }): JSX.Element {
  const [mode, setMode] = useState<CreateMode>("existing");
  const [path, setPath] = useState("");
  const [url, setUrl] = useState("");
  const [parent, setParent] = useState("");
  const [name, setName] = useState("");
  const [template, setTemplate] = useState<Template>("python");
  const [githubPrivate, setGithubPrivate] = useState(false);
  const [id, setId] = useState("");
  const [idTouched, setIdTouched] = useState(false);
  const [buildCommand, setBuildCommand] = useState("");
  const [testCommand, setTestCommand] = useState("");
  const [integrationBranch, setIntegrationBranch] = useState(DEFAULT_INTEGRATION_BRANCH);
  const [autoPrincipal, setAutoPrincipal] = useState(true);
  const [tools, setTools] = useState<ToolchainInfo | null>(null);
  const [toolsLoading, setToolsLoading] = useState(false);
  const [toolsLoaded, setToolsLoaded] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<OwnerActionResult | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const suggestedId = useMemo(() => {
    if (mode === "new") return suggestProjectId(name);
    if (mode === "clone") return suggestProjectId(url);
    return suggestProjectId(path);
  }, [mode, name, url, path]);

  useEffect(() => {
    if (!idTouched) setId(suggestedId);
  }, [suggestedId, idTouched]);

  useEffect(() => {
    if (mode !== "existing" || path.trim() === "") {
      setTools(null);
      setToolsLoaded(false);
      setToolsLoading(false);
      return;
    }
    let live = true;
    setToolsLoading(true);
    const timer = setTimeout(() => {
      void bridge.toolchain(path.trim())
        .then((info) => {
          if (!live) return;
          setTools(info);
          setToolsLoaded(true);
        })
        .catch(() => {
          if (!live) return;
          setTools(null);
          setToolsLoaded(true);
        })
        .finally(() => {
          if (live) setToolsLoading(false);
        });
    }, TOOLCHAIN_DEBOUNCE_MS);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [bridge, mode, path]);

  const idValid = ID_RE.test(id);
  const pathValid = mode !== "existing" || path.trim() !== "";
  const cloneValid = mode !== "clone" || (url.trim() !== "" && parent.trim() !== "");
  const newValid = mode !== "new" || (parent.trim() !== "" && name.trim() !== "");
  const branchValid = integrationBranch.trim() !== "" && !/\s/.test(integrationBranch.trim());
  const canFinish = idValid && pathValid && cloneValid && newValid && branchValid;

  function buildRequest(): ProjectCreateRequest {
    const request: ProjectCreateRequest = {
      mode,
      id,
      integration_branch: integrationBranch.trim(),
      auto_principal: autoPrincipal,
    };
    if (mode === "existing") request.path = path.trim();
    if (mode === "clone") {
      request.url = url.trim();
      request.parent = parent.trim();
    }
    if (mode === "new") {
      request.parent = parent.trim();
      request.name = name.trim();
      request.template = template;
      request.github_private_repo = githubPrivate;
    }
    if (buildCommand.trim() !== "") request.build_command = buildCommand.trim();
    if (testCommand.trim() !== "") request.test_command = testCommand.trim();
    return request;
  }

  async function createProject() {
    if (busy) return;
    setBusy(true);
    setActionError(null);
    try {
      const answer = await bridge.ownerAction("create_project", { ...buildRequest() });
      setResult(answer);
      setConfirming(false);
      if (answer.ok) onDone();
    } catch (err) {
      setActionError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  const modeFields = (
    <>
      {mode === "existing" && (
        <label className="field">
          <span>Folder path</span>
          <input aria-label="Folder path" value={path} spellCheck={false}
                 placeholder="C:\\path\\to\\your\\project"
                 onChange={(event) => setPath(event.currentTarget.value)} />
          <span className="field-hint">The git repository already on this computer. NEXUS reads it; it never moves or deletes it.</span>
        </label>
      )}
      {mode === "existing" && path.trim() !== "" && (
        <div className="setup-toolchain">
          {toolsLoading && <p className="muted">Checking tools…</p>}
          {!toolsLoading && toolsLoaded && tools === null && <p className="muted">{TOOLCHAIN_UNAVAILABLE}</p>}
          {!toolsLoading && toolsLoaded && tools !== null && (
            tools.tools.length === 0
              ? <p className="muted">No tools were reported for this folder.</p>
              : (
                <ul className="setup-tools" aria-label="Tools for workers">
                  {tools.tools.map((row, index) => (
                    <li key={`${row.tool}-${index}`}>
                      <strong>{row.tool}</strong>
                      <span> {row.version ?? "version unknown"}</span>
                      <span> · available to workers: {row.available_at_low ? "yes" : "no"}</span>
                      {row.note !== null && <span className="muted"> ({row.note})</span>}
                    </li>
                  ))}
                </ul>
              )
          )}
        </div>
      )}
      {mode === "clone" && (
        <div className="field-grid">
          <label className="field">
            <span>Repository URL</span>
            <input aria-label="Repository URL" value={url} spellCheck={false}
                   placeholder="https://github.com/you/project.git"
                   onChange={(event) => setUrl(event.currentTarget.value)} />
            <span className="field-hint">The copy is made on this computer; the remote is only read.</span>
          </label>
          <label className="field">
            <span>Parent folder</span>
            <input aria-label="Parent folder" value={parent} spellCheck={false}
                   placeholder="C:\\path\\to\\folder"
                   onChange={(event) => setParent(event.currentTarget.value)} />
            <span className="field-hint">The project is cloned into a new folder here.</span>
          </label>
        </div>
      )}
      {mode === "new" && (
        <div className="field-grid">
          <label className="field">
            <span>Parent folder</span>
            <input aria-label="Parent folder" value={parent} spellCheck={false}
                   placeholder="C:\\path\\to\\folder"
                   onChange={(event) => setParent(event.currentTarget.value)} />
            <span className="field-hint">The new project folder is created here.</span>
          </label>
          <label className="field">
            <span>Project name</span>
            <input aria-label="Project name" value={name} spellCheck={false}
                   placeholder="My project"
                   onChange={(event) => setName(event.currentTarget.value)} />
            <span className="field-hint">Used for the project id suggestion below.</span>
          </label>
          <label className="field">
            <span>Template</span>
            <select aria-label="Template" value={template}
                    onChange={(event) => setTemplate(event.currentTarget.value as Template)}>
              {TEMPLATES.map((value) => (
                <option key={value} value={value}>{TEMPLATE_LABELS[value]}</option>
              ))}
            </select>
          </label>
          <label className="setup-check">
            <input type="checkbox" aria-label="Also create a private GitHub repository"
                   checked={githubPrivate}
                   onChange={(event) => setGithubPrivate(event.currentTarget.checked)} />
            <span>Also create a private GitHub repository</span>
          </label>
        </div>
      )}
    </>
  );

  const sourceSummary = mode === "existing"
    ? `Existing folder: ${path.trim()}`
    : mode === "clone"
      ? `Clone from ${url.trim()} into ${parent.trim()}`
      : `New project ${name.trim()} in ${parent.trim()} (${TEMPLATE_LABELS[template]})`;

  return (
    <section className="setup-wizard card" aria-label="Project setup">
      <div className="setup-head">
        <h2 className="card-title">Set up a project</h2>
        <div className="card-sub">Choose where the project lives, then how NEXUS should build and check it.</div>
      </div>

      <div className="setup-body">
        <fieldset className="setup-modes">
          <legend>Where does the project live?</legend>
          {(["existing", "clone", "new"] as CreateMode[]).map((value) => (
            <label key={value} className="setup-mode">
              <input type="radio" name="setup-mode" aria-label={modeLabel(value)}
                     checked={mode === value} onChange={() => setMode(value)} />
              <span>{modeLabel(value)}</span>
            </label>
          ))}
        </fieldset>

        {modeFields}

        <div className="field-grid">
          <label className="field">
            <span>Project id</span>
            <input aria-label="Project id" value={id} spellCheck={false}
                   onChange={(event) => { setIdTouched(true); setId(event.currentTarget.value.toLowerCase()); }} />
            <span className={`field-hint ${id !== "" && !idValid ? "error" : ""}`}>
              2–40 lower-case letters, digits and “-”. Used for state folders and the API.
            </span>
          </label>
          <label className="field">
            <span>Build command</span>
            <input aria-label="Build command" value={buildCommand} spellCheck={false}
                   placeholder="For example: npm run build"
                   onChange={(event) => setBuildCommand(event.currentTarget.value)} />
            <span className="field-hint">Optional. Workers run this to check a build.</span>
          </label>
          <label className="field">
            <span>Test command</span>
            <input aria-label="Test command" value={testCommand} spellCheck={false}
                   placeholder="For example: npm test"
                   onChange={(event) => setTestCommand(event.currentTarget.value)} />
            <span className="field-hint">Optional. Workers run this before they hand work back.</span>
          </label>
          <label className="field">
            <span>Integration branch</span>
            <input aria-label="Integration branch" value={integrationBranch} spellCheck={false}
                   onChange={(event) => setIntegrationBranch(event.currentTarget.value)} />
            <span className={`field-hint ${!branchValid ? "error" : ""}`}>
              Approved work gathers here before it reaches your main branch.
            </span>
          </label>
        </div>

        <label className="setup-check">
          <input type="checkbox" aria-label="Let the principal work automatically"
                 checked={autoPrincipal}
                 onChange={(event) => setAutoPrincipal(event.currentTarget.checked)} />
          <span>Let the principal work automatically</span>
        </label>

        {result !== null && (
          <div className="setup-result" role={result.ok ? "status" : "alert"}>
            <p className={result.ok ? "" : "error"}>
              {result.message || (result.ok ? "The project was created." : "The project could not be created.")}
            </p>
          </div>
        )}
        {actionError !== null && <p className="error" role="alert">{actionError}</p>}
      </div>

      <div className="setup-foot">
        <button className="btn primary" type="button" disabled={!canFinish || busy}
                onClick={() => setConfirming(true)}>
          Finish
        </button>
      </div>

      {confirming && (
        <div className="confirm setup-confirm" role="alertdialog" aria-label="Confirm project creation">
          <p>Create this project?</p>
          <dl className="setup-summary">
            <dt>Source</dt><dd>{sourceSummary}</dd>
            <dt>Project id</dt><dd>{id}</dd>
            {buildCommand.trim() !== "" && <><dt>Build command</dt><dd>{buildCommand.trim()}</dd></>}
            {testCommand.trim() !== "" && <><dt>Test command</dt><dd>{testCommand.trim()}</dd></>}
            <dt>Integration branch</dt><dd>{integrationBranch.trim()}</dd>
            <dt>Automatic work</dt>
            <dd>{autoPrincipal ? "The principal starts work automatically." : "You start work yourself."}</dd>
            {mode === "new" && githubPrivate && <><dt>GitHub</dt><dd>A private GitHub repository will be created.</dd></>}
          </dl>
          <button className="btn primary" type="button" onClick={() => void createProject()} disabled={busy} autoFocus>
            {busy ? "Creating…" : "Create project"}
          </button>
          <button className="btn ghost" type="button" onClick={() => setConfirming(false)} disabled={busy}>
            Cancel
          </button>
        </div>
      )}
    </section>
  );
}
