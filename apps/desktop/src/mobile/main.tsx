// NEXUS Mobile shell and history router (mission R2, task R2-C).
//
// The server contract is `src/command_center/gateway.py`: the built app is served from `/app/` and the API from
// `/r/v1/...` on the same origin. This module is the only entry point of the mobile build (`mobile.html`). It is
// deliberately dependency-free: routes are matched by hand and navigation uses `history.pushState` + `popstate`, so
// the production CSP can stay `script-src 'self'` with no inline script and no framework router.
//
// Routes:
//   /app/                  projects (or /app/pair when the device has no credential)
//   /app/pair              pair this device (accepts a one-time `#<secret>` fragment, removed from history at boot)
//   /app/p/:id             project home
//   /app/p/:id/chat        conversation
//   /app/p/:id/controls    owner controls
//   /app/p/:id/goals       goal inspection and pause/resume/review
//   /app/p/:id/usage       today's usage summary and recent runs
//   /app/p/:id/operations  owner runtime settings (read-only at the phone's tier)
//   /app/p/:id/policies    provider usage policies (read-only; changed on the desktop)
//   /app/p/:id/diff/:task  read-only task diff
// Anything else, and any invalid id, resolves to /app/. Project and task ids are untrusted strings from the URL and
// are only accepted when they match the gateway's own id shapes.

import { StrictMode, useCallback, useEffect, useLayoutEffect, useMemo, useState, type MouseEvent as ReactMouseEvent, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import "../design/tokens.css";
import "../design/base.css";
import "./mobile.css";
import { MobileClient, MobileError } from "./client";
import { createCredentialStore, type CredentialStore } from "./storage";
import { NeedsRepairNotice, type MobileClientLike, type NavTarget } from "./shared";
import { PairScreen } from "./PairScreen";
import { ProjectsScreen } from "./ProjectsScreen";
import { ProjectHome } from "./ProjectHome";
import { ConversationScreen } from "./ConversationScreen";
import { ControlsScreen } from "./ControlsScreen";
import { TeamScreen } from "./TeamScreen";
import { DiffScreen } from "./DiffScreen";
import { GoalsScreen } from "./GoalsScreen";
import { UsageScreen } from "./UsageScreen";
import { ActivityScreen } from "./ActivityScreen";
import { OperationsScreen } from "./OperationsScreen";
import { ProviderPolicyScreen } from "./ProviderPolicyScreen";

const APP_ROOT = "/app/";
const PROJECT_ID = /^[a-z0-9][a-z0-9-]{1,39}$/;
const TASK_ID = /^[A-Za-z0-9_.-]{1,64}$/;

export type Route =
  | { name: "projects" }
  | { name: "pair" }
  | { name: "home"; projectId: string }
  | { name: "chat"; projectId: string }
  | { name: "controls"; projectId: string }
  | { name: "team"; projectId: string }
  | { name: "goals"; projectId: string }
  | { name: "usage"; projectId: string }
  | { name: "activity"; projectId: string }
  | { name: "operations"; projectId: string }
  | { name: "policies"; projectId: string }
  | { name: "diff"; projectId: string; taskId: string };

/**
 * The pure route matcher. Unknown paths and invalid ids are the projects route, which the shell canonicalises to
 * `/app/`; keeping the fallback here means no unknown path can select a project screen.
 */
export function matchRoute(pathname: string): Route {
  if (pathname !== "/app" && !pathname.startsWith(APP_ROOT)) return { name: "projects" };
  const rest = pathname.slice(APP_ROOT.length).split("/").filter((part) => part.length > 0);
  if (rest.length === 0) return { name: "projects" };
  if (rest.length === 1 && rest[0] === "pair") return { name: "pair" };
  if (rest[0] !== "p" || rest.length < 2) return { name: "projects" };

  const projectId = rest[1];
  if (!PROJECT_ID.test(projectId)) return { name: "projects" };
  if (rest.length === 2) return { name: "home", projectId };

  const section = rest[2];
  if (rest.length === 3 && section === "chat") return { name: "chat", projectId };
  if (rest.length === 3 && section === "controls") return { name: "controls", projectId };
  if (rest.length === 3 && section === "team") return { name: "team", projectId };
  if (rest.length === 3 && section === "goals") return { name: "goals", projectId };
  if (rest.length === 3 && section === "usage") return { name: "usage", projectId };
  if (rest.length === 3 && section === "activity") return { name: "activity", projectId };
  if (rest.length === 3 && section === "operations") return { name: "operations", projectId };
  if (rest.length === 3 && section === "policies") return { name: "policies", projectId };
  if (rest.length === 4 && section === "diff" && TASK_ID.test(rest[3])) {
    return { name: "diff", projectId, taskId: rest[3] };
  }
  return { name: "projects" };
}

/**
 * Read a pairing link fragment (`/app/pair#<secret>`) and immediately replace the history entry with `/app/pair`.
 * The secret must never stay in the URL, so this runs before anything renders; only the pair screen receives it.
 * `replace` is injected so the behaviour is testable without a browser.
 */
export function takePairFragment(
  loc: Pick<Location, "pathname" | "hash">,
  replace: (url: string) => void,
): string | null {
  if (loc.pathname !== "/app/pair" && loc.pathname !== "/app/pair/") return null;
  const hash = loc.hash.startsWith("#") ? loc.hash.slice(1) : loc.hash;
  if (hash === "") return null;
  replace("/app/pair");
  try {
    return decodeURIComponent(hash);
  } catch {
    return hash; // a malformed escape sequence is still an opaque secret; never throw it away
  }
}

function navPath(projectId: string, target: NavTarget): string {
  return target === "home" ? `/app/p/${projectId}` : `/app/p/${projectId}/${target}`;
}

/** `/app/` when the location is not a canonical route for the projects screen (unknown path or invalid id). */
function projectsFallback(pathname: string): "/app/" | null {
  if (matchRoute(pathname).name !== "projects") return null;
  return pathname === "/app" || pathname === "/app/" ? null : "/app/";
}

export interface MobileAppProps {
  client: MobileClientLike;
  store: CredentialStore;
  /** Already-read pairing fragment (see `takePairFragment`); supplied by the bootstrap only. */
  initialSecret?: string | null;
}

/**
 * The shell proper, with the client and credential store injected. The bootstrap passes the real `MobileClient`
 * and the store from `createCredentialStore`; tests pass fakes and control `window.location`.
 */
export function MobileApp({ client, store, initialSecret = null }: MobileAppProps) {
  const [route, setRoute] = useState<Route>(() => matchRoute(window.location.pathname));
  const [booted, setBooted] = useState(false);
  const [hasCredential, setHasCredential] = useState(false);
  const [secret, setSecret] = useState<string | null>(initialSecret);

  const navigate = useCallback((to: string, options: { replace?: boolean } = {}) => {
    if (options.replace) window.history.replaceState(window.history.state, "", to);
    else window.history.pushState(window.history.state, "", to);
    setRoute(matchRoute(to));
  }, []);

  const goPair = useCallback(() => {
    setHasCredential(false);
    navigate("/app/pair", { replace: true });
  }, [navigate]);

  // One credential read decides the first screen: no credential means the pair screen, never a project screen.
  useLayoutEffect(() => {
    let alive = true;
    store
      .load()
      .then((credential) => {
        if (!alive) return;
        const present = credential !== null;
        const current = matchRoute(window.location.pathname);
        const fallback = projectsFallback(window.location.pathname);
        if (!present && current.name !== "pair") {
          window.history.replaceState(window.history.state, "", "/app/pair");
          setRoute({ name: "pair" });
        } else if (fallback) {
          window.history.replaceState(window.history.state, "", fallback);
          setRoute({ name: "projects" });
        } else {
          setRoute(current);
        }
        setHasCredential(present);
        setBooted(true);
      })
      .catch(() => {
        if (!alive) return;
        // An unreadable store is treated like a missing pairing rather than a broken project screen.
        window.history.replaceState(window.history.state, "", "/app/pair");
        setRoute({ name: "pair" });
        setHasCredential(false);
        setBooted(true);
      });
    return () => {
      alive = false;
    };
  }, [store]);

  useEffect(() => {
    const onPop = () => setRoute(matchRoute(window.location.pathname));
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  // Any revoked/expired device (401 without `pending`) returns to pairing, wherever the request came from. A pending
  // device is not redirected: the pair screen polls until the owner confirms it.
  const guarded = useMemo<MobileClientLike>(() => {
    const guard = (error: unknown) => {
      if (error instanceof MobileError && error.kind === "unauthorized" && error.pending !== true) goPair();
    };
    return {
      pair: (value: string) => client.pair(value),
      async get<T>(pathWithQuery: string): Promise<T> {
        try {
          return await client.get<T>(pathWithQuery);
        } catch (error) {
          guard(error);
          throw error;
        }
      },
      async command(projectId, kind, args, options) {
        try {
          return await client.command(projectId, kind, args, options);
        } catch (error) {
          guard(error);
          throw error;
        }
      },
      async checkConfirmed(): Promise<boolean> {
        try {
          return await client.checkConfirmed();
        } catch (error) {
          guard(error);
          throw error;
        }
      },
    };
  }, [client, goPair]);

  const onPaired = useCallback(() => {
    setSecret(null); // the one-time secret is spent; keep it out of every later render
    setHasCredential(true);
    navigate("/app/", { replace: true });
  }, [navigate]);

  // Let ordinary <a href="/app/..."> links navigate client-side; buttons call `navigate` directly.
  function handleClick(event: ReactMouseEvent<HTMLDivElement>) {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
      return;
    }
    const target = event.target;
    if (!(target instanceof Element)) return;
    const anchor = target.closest("a[href]");
    if (!anchor) return;
    const href = anchor.getAttribute("href") ?? "";
    if (href !== "/app" && !href.startsWith(APP_ROOT)) return;
    event.preventDefault();
    navigate(href);
  }

  if (!booted) return null;

  let screen: ReactNode;
  if (route.name === "pair" || !hasCredential) {
    screen = (
      <PairScreen
        client={guarded}
        initialSecret={secret ?? undefined}
        persistent={store.persistent}
        onPaired={onPaired}
      />
    );
  } else {
    switch (route.name) {
      case "projects":
        screen = <ProjectsScreen client={guarded} onOpen={(projectId) => navigate(`/app/p/${projectId}`)} onPairAgain={goPair} />;
        break;
      case "home":
        screen = (
          <ProjectHome
            client={guarded}
            projectId={route.projectId}
            onNavigate={(target) => navigate(navPath(route.projectId, target))}
            onPairAgain={goPair}
          />
        );
        break;
      case "chat":
        screen = (
          <ConversationScreen
            client={guarded}
            projectId={route.projectId}
            onNavigate={(target) => navigate(navPath(route.projectId, target))}
            onPairAgain={goPair}
          />
        );
        break;
      case "controls":
        screen = (
          <ControlsScreen
            client={guarded}
            projectId={route.projectId}
            onNavigate={(target) => navigate(navPath(route.projectId, target))}
            onPairAgain={goPair}
          />
        );
        break;
      case "team":
        screen = (
          <TeamScreen
            client={guarded}
            projectId={route.projectId}
            onBack={() => navigate(`/app/p/${route.projectId}`)}
            onPairAgain={goPair}
          />
        );
        break;
      case "goals":
        screen = (
          <GoalsScreen
            client={guarded}
            projectId={route.projectId}
            onBack={() => navigate(`/app/p/${route.projectId}`)}
            onPairAgain={goPair}
          />
        );
        break;
      case "usage":
        screen = (
          <UsageScreen
            client={guarded}
            projectId={route.projectId}
            onBack={() => navigate(`/app/p/${route.projectId}`)}
            onPairAgain={goPair}
          />
        );
        break;
      case "activity":
        screen = (
          <ActivityScreen
            client={guarded}
            projectId={route.projectId}
            onBack={() => navigate(`/app/p/${route.projectId}`)}
            onPairAgain={goPair}
          />
        );
        break;
      case "operations":
        screen = (
          <OperationsScreen
            client={guarded}
            projectId={route.projectId}
            onBack={() => navigate(`/app/p/${route.projectId}`)}
            onPairAgain={goPair}
          />
        );
        break;
      case "policies":
        screen = (
          <ProviderPolicyScreen
            client={guarded}
            onBack={() => navigate(`/app/p/${route.projectId}`)}
            onPairAgain={goPair}
          />
        );
        break;
      case "diff":
        screen = (
          <DiffScreen
            client={guarded}
            projectId={route.projectId}
            taskId={route.taskId}
            onBack={() => navigate(`/app/p/${route.projectId}`)}
            onPairAgain={goPair}
          />
        );
        break;
    }
  }

  return (
    <div className="mt-router" onClick={handleClick}>
      {/*
        G7/T7A: the persisted re-pair notice belongs to the shell, not to one route, so a reload shows the way back
        to pairing before any screen request completes. It is deliberately absent on the pair route (the owner is
        already pairing) and remounts on each route change (`key`), which re-reads the flag once — no polling — so a
        notice cannot linger after a new pairing cleared it.
      */}
      {route.name !== "pair" && (
        <NeedsRepairNotice key={route.name} client={client} onPairAgain={goPair} />
      )}
      {screen}
    </div>
  );
}

/** Render the real shell. Kept separate from the module guard so tests can import the exports without booting. */
async function bootstrap(): Promise<void> {
  const rootElement = document.getElementById("root");
  if (!rootElement) return;
  // The fragment must leave history before the app renders or the store opens; it is handed to the pair screen only.
  const initialSecret = takePairFragment(window.location, (url) =>
    window.history.replaceState(window.history.state, "", url),
  );
  const store = await createCredentialStore();
  const client = new MobileClient({ storage: store });
  createRoot(rootElement).render(
    <StrictMode>
      <MobileApp client={client} store={store} initialSecret={initialSecret} />
    </StrictMode>,
  );
}

if (typeof document !== "undefined" && import.meta.env.MODE !== "test") {
  void bootstrap();
}
