// Team identity (DESIGN_SYSTEM.md §4). Identity is derived from observed runtime fields only.

export type AgentRole = "principal" | "advisor" | "worker" | "owner" | "supervisor" | "system";

export interface AgentIdentity {
  role: AgentRole;
  label: string;
  mark: string;
  tone: "blue" | "violet" | "emerald" | "amber" | "slate";
  shape: "hex" | "diamond" | "square" | "circle";
}

export function agentIdentity(role: string | null | undefined, id?: string | null): AgentIdentity {
  switch (role) {
    case "principal":
      return { role: "principal", label: "Principal", mark: "P", tone: "blue", shape: "hex" };
    case "advisor":
      return { role: "advisor", label: "Advisor", mark: "A", tone: "violet", shape: "diamond" };
    case "worker":
      return { role: "worker", label: id ? `Worker ${id}` : "Worker", mark: (id ?? "W").slice(0, 3), tone: "emerald",
               shape: "square" };
    case "owner":
      return { role: "owner", label: "Owner", mark: "O", tone: "amber", shape: "circle" };
    case "supervisor":
      return { role: "supervisor", label: "Supervisor", mark: "S", tone: "slate", shape: "square" };
    default:
      return { role: "system", label: role || "System", mark: "·", tone: "slate", shape: "square" };
  }
}
