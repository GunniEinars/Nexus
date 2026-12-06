// Projects list (mission R2, task R2-B): GET /r/v1/projects, one card per project with its supervisor state. The
// device only ever sees the projects it was paired for (the gateway enforces scope). Names and ids are untrusted text.
import { useEffect, useState } from "react";
import { ChevronRight } from "lucide-react";
import type { ProjectSummary } from "../api/types";
import {
  BrandHeader, EmptyState, ErrorNotice, Loading, MobileSurface, ScreenHeader,
  type MobileClientLike,
} from "./shared";

function supervisorLabel(project: ProjectSummary): { label: string; tone: string } {
  const sup = project.supervisor;
  if (!sup.running) return { label: "supervisor offline", tone: "slate" };
  if (sup.paused) return { label: "running · paused", tone: "amber" };
  return { label: "running", tone: "emerald" };
}

export function ProjectsScreen({ client, onOpen, onPairAgain }: {
  client: MobileClientLike;
  onOpen: (projectId: string) => void;
  onPairAgain?: () => void;
}) {
  const [projects, setProjects] = useState<ProjectSummary[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let alive = true;
    setProjects(null);
    setError(null);
    client.get<{ projects: ProjectSummary[] }>("/r/v1/projects")
      .then((page) => { if (alive) setProjects(Array.isArray(page.projects) ? page.projects : []); })
      .catch((e) => { if (alive) setError(e); });
    return () => { alive = false; };
  }, [client, reload]);

  return (
    <MobileSurface>
      <div className="mt-main is-notabbed">
        <BrandHeader />
        <ScreenHeader title="Projects" subtitle="Choose where to work" />

        {error != null ? (
          <ErrorNotice error={error} onRetry={() => setReload((n) => n + 1)} onPairAgain={onPairAgain} />
        ) : projects === null ? (
          <Loading label="Loading projects…" />
        ) : projects.length === 0 ? (
          <EmptyState
            title="No projects"
            detail="This device is not paired to any project yet. Pair it from the NEXUS workstation."
          />
        ) : (
          <ul className="mt-list" aria-label="Projects">
            {projects.map((project) => {
              const state = supervisorLabel(project);
              const name = project.name ?? project.id;
              return (
                <li key={project.id}>
                  <button type="button" className="mt-project mt-touch" onClick={() => onOpen(project.id)}>
                    {/* D11: the name and the slug are separate elements; the slug is its own muted line and the
                        full name is always available in `title` even when the two-line clamp adds an ellipsis. */}
                    <span className="mt-row-main mt-project-text">
                      <span className="mt-project-name" title={name}>{name}</span>
                      <span className="mt-project-id mt-muted">{project.id}</span>
                    </span>
                    <span className={`mt-state mt-tone-${state.tone}`}>
                      <span className="mt-dot" aria-hidden />
                      {state.label}
                    </span>
                    <ChevronRight size={18} aria-hidden />
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </MobileSurface>
  );
}
